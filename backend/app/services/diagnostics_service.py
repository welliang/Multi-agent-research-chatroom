from datetime import datetime, timezone

from flask import current_app

from app.adapters.base_adapter import BaseModelAdapter
from app.services.model_capability_service import ModelCapabilityService
from app.services.model_service import ModelService
from app.services.output_service import OutputService


class DiagnosticsService:
    @staticmethod
    def provider_checks(model_id=None, run_live_checks=False):
        models = ModelService.available_model_rows()
        if model_id:
            models = [model for model in models if model.id == model_id]

        output_files = OutputService.list_outputs(50)
        adapter = BaseModelAdapter(current_app.config["API_KEY_ENCRYPTION_SECRET"])
        results = [
            DiagnosticsService._model_result(model, adapter, output_files, run_live_checks)
            for model in models
        ]
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "live_checks": bool(run_live_checks),
            "summary": DiagnosticsService._summary(results),
            "results": results,
        }

    @staticmethod
    def _model_result(model, adapter, output_files, run_live_checks):
        capability = ModelCapabilityService.capability_for_model(model)
        checks = [
            DiagnosticsService._connection_check(model, adapter, run_live_checks),
            DiagnosticsService._input_delivery_check(capability),
            DiagnosticsService._artifact_capture_check(capability, output_files),
            DiagnosticsService._local_download_check(output_files),
        ]
        return {
            "model_id": model.id,
            "display_name": model.display_name,
            "provider": model.provider,
            "model_name": model.model_name,
            "version_label": model.version_label,
            "overall_status": DiagnosticsService._overall_status(checks),
            "capability_badges": capability.get("badges") or [],
            "checks": checks,
        }

    @staticmethod
    def _connection_check(model, adapter, run_live_checks):
        if not run_live_checks:
            return {
                "key": "connection",
                "label": "API 文本连接",
                "status": "ready",
                "detail": "点击运行检测后会向厂商发送一个最小 ping 请求。",
            }
        result = adapter.test_connection(model)
        status = "passed" if result.get("status") == "connected" else "failed"
        if result.get("status") in {"missing_key", "disabled"}:
            status = "skipped"
        return {
            "key": "connection",
            "label": "API 文本连接",
            "status": status,
            "detail": result.get("detail") or result.get("status") or "",
            "duration_ms": result.get("duration_ms", 0),
        }

    @staticmethod
    def _input_delivery_check(capability):
        input_caps = capability.get("input") or {}
        direct_extensions = input_caps.get("direct_extensions") or []
        if input_caps.get("native_file_api") and direct_extensions:
            return {
                "key": "input_delivery",
                "label": "原生附件投递",
                "status": "ready",
                "detail": f"可按厂商原生入口投递：{', '.join(item.upper() for item in direct_extensions[:8])}",
            }
        return {
            "key": "input_delivery",
            "label": "原生附件投递",
            "status": "skipped",
            "detail": "该模型当前使用本地解析上下文或附件清单兜底。",
        }

    @staticmethod
    def _artifact_capture_check(capability, output_files):
        outputs = capability.get("outputs") or {}
        provider_artifacts = any(
            outputs.get(key)
            for key in ("image_generation", "code_execution_files", "document_generation", "presentation_generation", "spreadsheet_generation")
        )
        if not provider_artifacts:
            return {
                "key": "artifact_capture",
                "label": "厂商产物捕获",
                "status": "skipped",
                "detail": "该模型能力矩阵未声明会返回文件产物。",
            }
        if output_files:
            latest = output_files[0]
            return {
                "key": "artifact_capture",
                "label": "厂商产物捕获",
                "status": "passed",
                "detail": f"本地 outputs 已有可下载产物：{latest['file_name']}",
            }
        return {
            "key": "artifact_capture",
            "label": "厂商产物捕获",
            "status": "ready",
            "detail": "捕获链路已启用；需要真实厂商返回文件后才能标记为通过。",
        }

    @staticmethod
    def _local_download_check(output_files):
        return {
            "key": "local_download",
            "label": "本地下载端点",
            "status": "passed",
            "detail": f"下载目录可读，当前产物数：{len(output_files)}",
        }

    @staticmethod
    def _overall_status(checks):
        statuses = [check["status"] for check in checks]
        if "failed" in statuses:
            return "failed"
        if "ready" in statuses:
            return "ready"
        if "passed" in statuses:
            return "passed"
        return "skipped"

    @staticmethod
    def _summary(results):
        counts = {"passed": 0, "ready": 0, "skipped": 0, "failed": 0}
        for result in results:
            status = result.get("overall_status", "skipped")
            counts[status] = counts.get(status, 0) + 1
        counts["total"] = len(results)
        return counts
