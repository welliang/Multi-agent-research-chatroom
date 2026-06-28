from flask import Blueprint, request, send_file

from app.services.conversation_service import ConversationService
from app.services.file_service import FileService
from app.services.image_generation_service import ImageGenerationError, ImageGenerationService
from app.services.log_service import LogService
from app.services.output_service import OutputService
from app.utils.error_utils import api_error, api_success


tool_bp = Blueprint("tools", __name__)


@tool_bp.post("/read_table")
def read_table():
    payload = request.get_json(silent=True) or {}
    file_id = payload.get("file_id")
    if not file_id:
        return api_error("VALIDATION_ERROR", "file_id 不能为空")
    preview = FileService.preview(file_id, 1, int(payload.get("preview_rows", 20)))
    lines = preview["content"].splitlines()
    columns = lines[0].split("\t") if lines else []
    rows = [line.split("\t") for line in lines[1:]]
    LogService.log_tool("read_table", {"file_id": file_id}, f"读取 {len(rows)} 行预览")
    return api_success({"columns": columns, "rows_preview": rows, "row_count": len(rows), "column_count": len(columns)})


@tool_bp.post("/export_markdown")
def export_markdown():
    payload = request.get_json(silent=True) or {}
    conversation_id = payload.get("conversation_id")
    if not conversation_id:
        return api_error("VALIDATION_ERROR", "conversation_id 不能为空")
    content = ConversationService.export_markdown(conversation_id)
    output_file = OutputService.save_text_output(f"{conversation_id}.md", content)
    LogService.log_tool("markdown_export", {"conversation_id": conversation_id}, "已生成 Markdown 导出内容")
    return api_success({"content": content, "output_file": output_file})


@tool_bp.get("/outputs")
def list_outputs():
    return api_success({"outputs": OutputService.list_outputs(request.args.get("limit", 100))})


@tool_bp.get("/outputs/download")
def download_output():
    try:
        target = OutputService.resolve_output(request.args.get("path", ""))
    except FileNotFoundError:
        return api_error("OUTPUT_NOT_FOUND", "生成结果不存在", status_code=404)
    except ValueError:
        return api_error("OUTPUT_PATH_NOT_ALLOWED", "生成结果路径不合法")
    return send_file(target, as_attachment=True, download_name=target.name)


@tool_bp.post("/generate_image")
def generate_image():
    payload = request.get_json(silent=True) or {}
    prompt = payload.get("prompt", "")
    model_id = payload.get("model_id")
    if not model_id:
        return api_error("VALIDATION_ERROR", "model_id cannot be empty")
    try:
        result = ImageGenerationService.generate(
            model_id=model_id,
            prompt=prompt,
            image_model=payload.get("image_model", ""),
            size=payload.get("size", "1024x1024"),
            file_ids=payload.get("file_ids") or [],
            max_images=payload.get("max_images", 1),
            output_format=payload.get("output_format", "png"),
            response_format=payload.get("response_format", "b64_json"),
            watermark=bool(payload.get("watermark", False)),
            web_search=bool(payload.get("web_search", False)),
            sequential_image_generation=payload.get("sequential_image_generation"),
        )
        LogService.log_tool(
            "image_generation",
            {
                "model_id": model_id,
                "image_model": result["image_model"],
                "size": result["size"],
                "max_images": result.get("max_images", 1),
                "reference_image_count": result.get("reference_image_count", 0),
                "prompt_chars": len((prompt or "").strip()),
            },
            f"generated {len(result['outputs'])} image file(s)",
            duration_ms=result["duration_ms"],
        )
        return api_success(result)
    except ImageGenerationError as error:
        LogService.log_tool(
            "image_generation",
            {"model_id": model_id, "size": payload.get("size", "1024x1024")},
            "image generation failed",
            status="failed",
            error_code=error.code,
            error_message=error.message,
        )
        return api_error(error.code, error.message, status_code=error.status_code)


@tool_bp.post("/run_python")
def run_python():
    return api_error("TOOL_NOT_ENABLED", "Python 执行工具第一版默认关闭，需要在设置中显式开启")
