class ThinkingPolicy:
    TASK_DEFAULTS = {
        "literature": "brief",
        "review": "standard",
        "code": "standard",
        "methodology": "deep",
        "experiment": "standard",
    }

    BUDGETS = {
        "off": 0,
        "none": 0,
        "auto": 2048,
        "on": 4096,
        "low": 1024,
        "medium": 4096,
        "high": 8192,
        "max": 16384,
        "xhigh": 16384,
        "brief": 1024,
        "standard": 4096,
        "deep": 8192,
    }

    OFF_VALUES = {"off", "none", "disabled", "false", "0"}

    def resolve(self, model_config, user_mode="auto", task_type="chat"):
        requested = user_mode or model_config.thinking_mode or "auto"
        if not model_config.support_thinking or requested in self.OFF_VALUES:
            mode = "off"
        elif requested == "auto":
            mode = self._auto_mode(model_config, task_type)
        else:
            mode = requested

        return {
            "effective_thinking_mode": mode,
            "thinking_budget": self.BUDGETS.get(mode, 0),
            "show_thinking_animation": mode not in self.OFF_VALUES,
            "show_reasoning_summary": bool(model_config.show_reasoning_summary and mode not in self.OFF_VALUES),
            "provider_specific_params": {},
        }

    def _auto_mode(self, model_config, task_type):
        current = model_config.thinking_mode or ""
        if current and current != "auto":
            return current
        model_name = (model_config.model_name or "").lower()
        provider = (model_config.provider or "").lower()
        version_label = (model_config.version_label or "").lower()
        if provider == "openai_responses":
            return "high" if task_type in {"methodology", "review"} else "medium"
        if provider == "deepseek":
            return "max" if task_type in {"methodology", "review"} else "high"
        if provider == "qwen" or model_name.startswith("qwen"):
            return "on"
        if version_label in {"zai", "moonshot", "gemini"} or model_name.startswith(("glm-", "kimi-", "gemini-")):
            return "on" if version_label != "gemini" else "medium"
        return self.TASK_DEFAULTS.get(task_type, "standard")
