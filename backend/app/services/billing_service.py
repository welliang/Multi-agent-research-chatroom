from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import current_app

from app.models.db_models import Message, ModelConfig
from app.services.pricing_service import PricingService


class BillingService:
    @staticmethod
    def summary():
        tz = BillingService._timezone()
        now = datetime.now(tz)
        starts = {
            "day": datetime.combine(now.date(), time.min, tzinfo=tz),
            "week": datetime.combine((now - timedelta(days=now.weekday())).date(), time.min, tzinfo=tz),
            "month": datetime.combine(now.replace(day=1).date(), time.min, tzinfo=tz),
        }
        series_start = datetime.combine((now - timedelta(days=29)).date(), time.min, tzinfo=tz)
        series_keys = [(series_start + timedelta(days=index)).date().isoformat() for index in range(30)]

        totals = BillingService._empty_summary()
        ranges = {key: BillingService._empty_summary() for key in ["day", "week", "month", "all"]}
        by_model = {}
        by_tool = {}
        series = {key: BillingService._empty_summary(date=key) for key in series_keys}
        notes = set()

        rows = (
            Message.query.filter(
                Message.role == "assistant",
                Message.model_id.isnot(None),
                Message.status == "completed",
            )
            .order_by(Message.created_at.asc())
            .all()
        )
        model_ids = [row.model_id for row in rows if row.model_id]
        models = {model.id: model for model in ModelConfig.query.filter(ModelConfig.id.in_(model_ids)).all()} if model_ids else {}
        # Price is identical for a given model_id; compute once instead of per row.
        prices = {model_id: PricingService.price_for_model(model) for model_id, model in models.items()}

        for row in rows:
            model = models.get(row.model_id)
            if not model:
                continue
            usage = BillingService._usage_for_message(row)
            price = prices[row.model_id]
            cost = PricingService.estimate_cost_usd(usage["input_tokens"], usage["output_tokens"], price)
            estimated = bool(usage["estimated"] or price.estimated)
            if estimated:
                notes.add("部分模型价格或历史 usage 为估算值。")

            item = {
                "input_tokens": usage["input_tokens"],
                "output_tokens": usage["output_tokens"],
                "total_tokens": usage["input_tokens"] + usage["output_tokens"],
                "token_cost_usd": cost,
                "tool_cost_usd": 0.0,
                "total_cost_usd": cost,
                "estimated": estimated,
            }
            BillingService._add(totals, item)
            BillingService._add(ranges["all"], item)

            created_at = BillingService._to_local(row.created_at, tz)
            for key, start in starts.items():
                if created_at >= start:
                    BillingService._add(ranges[key], item)

            date_key = created_at.date().isoformat()
            if date_key in series:
                BillingService._add(series[date_key], item)

            model_bucket = by_model.setdefault(
                row.model_id,
                {
                    **BillingService._empty_summary(),
                    "model_id": row.model_id,
                    "display_name": model.display_name,
                    "provider": model.provider,
                    "model_name": model.model_name,
                    "price": price.public_dict(),
                },
            )
            BillingService._add(model_bucket, item)
            model_bucket["estimated"] = bool(model_bucket["estimated"] or estimated)

            for tool_item in BillingService._tool_items_for_message(row):
                if tool_item["estimated"]:
                    notes.add("部分工具调用价格因厂商未在返回中提供 usage，当前只做调用次数和保守估算。")
                tool_cost_item = {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": 0,
                    "token_cost_usd": 0.0,
                    "tool_cost_usd": tool_item["total_cost_usd"],
                    "total_cost_usd": tool_item["total_cost_usd"],
                    "estimated": tool_item["estimated"],
                }
                BillingService._add(totals, tool_cost_item)
                BillingService._add(ranges["all"], tool_cost_item)
                for key, start in starts.items():
                    if created_at >= start:
                        BillingService._add(ranges[key], tool_cost_item)
                if date_key in series:
                    BillingService._add(series[date_key], tool_cost_item)

                tool_bucket = by_tool.setdefault(
                    tool_item["kind"],
                    {
                        "kind": tool_item["kind"],
                        "label": tool_item["label"],
                        "calls": 0,
                        "units": 0,
                        "total_cost_usd": 0.0,
                        "estimated": False,
                        "source": tool_item["source"],
                        "note": tool_item["note"],
                    },
                )
                tool_bucket["calls"] += int(tool_item["calls"] or 0)
                tool_bucket["units"] += int(tool_item["units"] or 0)
                tool_bucket["total_cost_usd"] += float(tool_item["total_cost_usd"] or 0.0)
                tool_bucket["estimated"] = bool(tool_bucket["estimated"] or tool_item["estimated"])

        return {
            "generated_at": now.isoformat(),
            "currency": "USD",
            "ranges": {key: BillingService._rounded(value) for key, value in ranges.items()},
            "by_model": [
                BillingService._rounded(item)
                for item in sorted(by_model.values(), key=lambda value: value["total_cost_usd"], reverse=True)
            ],
            "by_tool": [
                BillingService._rounded_tool(item)
                for item in sorted(by_tool.values(), key=lambda value: (value["total_cost_usd"], value["calls"]), reverse=True)
            ],
            "series": [BillingService._rounded(series[key]) for key in series_keys],
            "totals": BillingService._rounded(totals),
            "notes": sorted(notes),
        }

    @staticmethod
    def _usage_for_message(row):
        metadata = row.meta or {}
        usage = metadata.get("usage") if isinstance(metadata.get("usage"), dict) else {}
        input_tokens = BillingService._safe_int(usage.get("input_tokens"))
        output_tokens = BillingService._safe_int(usage.get("output_tokens"))
        estimated = bool(usage.get("estimated", False))
        if output_tokens <= 0:
            output_tokens = max(0, int(row.token_count or 0))
            estimated = True
        return {
            "input_tokens": max(0, input_tokens),
            "output_tokens": max(0, output_tokens),
            "estimated": estimated or input_tokens <= 0,
        }

    @staticmethod
    def _tool_items_for_message(row):
        metadata = row.meta or {}
        runtime = metadata.get("runtime") if isinstance(metadata.get("runtime"), dict) else {}
        items = []

        web_search = metadata.get("web_search") if isinstance(metadata.get("web_search"), dict) else None
        runtime_web_search = runtime.get("web_search") if isinstance(runtime.get("web_search"), dict) else None
        for payload in (web_search, runtime_web_search):
            if not payload:
                continue
            kind = "external_web_search" if payload.get("external_fallback") else "native_web_search"
            items.append(BillingService._tool_item(kind, units=max(1, BillingService._safe_int(payload.get("result_count")))))

        image_generation = runtime.get("image_generation") if isinstance(runtime.get("image_generation"), dict) else None
        output_artifacts = runtime.get("output_artifacts") if isinstance(runtime.get("output_artifacts"), list) else []
        if image_generation:
            units = max(1, len(output_artifacts), BillingService._safe_int(image_generation.get("max_images")))
            items.append(BillingService._tool_item("image_generation", units=units))
            if image_generation.get("web_search"):
                items.append(BillingService._tool_item("native_web_search", units=1))
        if output_artifacts:
            items.append(BillingService._tool_item("output_artifact", units=len(output_artifacts)))
        return items

    @staticmethod
    def _tool_item(kind, units=1):
        catalog = {
            "external_web_search": {
                "label": "外部联网搜索",
                "unit_cost_usd": 0.0,
                "estimated": False,
                "source": "Bing News RSS fallback",
                "note": "无 API Key 后备检索，本项目侧不产生额外厂商费用。",
            },
            "native_web_search": {
                "label": "厂商原生联网",
                "unit_cost_usd": 0.0,
                "estimated": True,
                "source": "provider web-search billing",
                "note": "不同厂商可能按请求、token 或工具调用计费；请以厂商账单为准。",
            },
            "image_generation": {
                "label": "图像生成",
                "unit_cost_usd": 0.0,
                "estimated": True,
                "source": "provider image-model billing",
                "note": "图像模型常按张数、分辨率或模型档位计费；当前记录张数并保守标记估算。",
            },
            "output_artifact": {
                "label": "结果文件入库",
                "unit_cost_usd": 0.0,
                "estimated": False,
                "source": "local output storage",
                "note": "本地保存生成文件，不额外产生厂商费用。",
            },
        }
        rule = catalog.get(kind) or catalog["output_artifact"]
        safe_units = max(1, int(units or 1))
        return {
            "kind": kind,
            "label": rule["label"],
            "calls": 1,
            "units": safe_units,
            "total_cost_usd": float(rule["unit_cost_usd"]) * safe_units,
            "estimated": bool(rule["estimated"]),
            "source": rule["source"],
            "note": rule["note"],
        }

    @staticmethod
    def _add(bucket, item):
        bucket["input_tokens"] += int(item.get("input_tokens") or 0)
        bucket["output_tokens"] += int(item.get("output_tokens") or 0)
        bucket["total_tokens"] += int(item.get("total_tokens") or 0)
        bucket["token_cost_usd"] += float(item.get("token_cost_usd", item.get("total_cost_usd")) or 0.0)
        bucket["tool_cost_usd"] += float(item.get("tool_cost_usd") or 0.0)
        bucket["total_cost_usd"] += float(item.get("total_cost_usd") or 0.0)
        bucket["estimated"] = bool(bucket.get("estimated") or item.get("estimated"))

    @staticmethod
    def _empty_summary(date=None):
        payload = {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "token_cost_usd": 0.0,
            "tool_cost_usd": 0.0,
            "total_cost_usd": 0.0,
            "estimated": False,
        }
        if date is not None:
            payload["date"] = date
        return payload

    @staticmethod
    def _rounded(item):
        payload = dict(item)
        payload["token_cost_usd"] = round(float(payload.get("token_cost_usd") or 0.0), 6)
        payload["tool_cost_usd"] = round(float(payload.get("tool_cost_usd") or 0.0), 6)
        payload["total_cost_usd"] = round(float(payload.get("total_cost_usd") or 0.0), 6)
        return payload

    @staticmethod
    def _rounded_tool(item):
        payload = dict(item)
        payload["total_cost_usd"] = round(float(payload.get("total_cost_usd") or 0.0), 6)
        return payload

    @staticmethod
    def _timezone():
        name = current_app.config.get("BILLING_TIMEZONE") or "Asia/Shanghai"
        try:
            return ZoneInfo(name)
        except Exception:
            if name == "Asia/Shanghai":
                return timezone(timedelta(hours=8))
            return timezone.utc

    @staticmethod
    def _to_local(value, tz):
        if value is None:
            return datetime.now(tz)
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(tz)

    @staticmethod
    def _safe_int(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0
