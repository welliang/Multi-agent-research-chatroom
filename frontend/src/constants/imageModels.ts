import type { ImageModelOption } from "../types";

export const DOUBAO_SEEDREAM_IMAGE_MODEL_ID = "doubao-seedream-5-0-260128";

export const SEEDREAM_SIZE_OPTIONS = [
  "2048x2048",
  "2304x1728",
  "1728x2304",
  "2848x1600",
  "1600x2848",
  "2496x1664",
  "1664x2496",
  "3136x1344",
  "2K",
  "3K",
  "4K"
];

export const IMAGE_MODEL_OPTIONS: ImageModelOption[] = [
  {
    image_model_id: DOUBAO_SEEDREAM_IMAGE_MODEL_ID,
    display_name: "Doubao-Seedream-5.0-lite",
    provider_family: "doubao",
    description: "文生图 / 图生图 / 参考图组图",
    supports_reference_images: true,
    supports_batch: true,
    max_images: 15,
    default_size: "2048x2048",
    sizes: SEEDREAM_SIZE_OPTIONS,
    output_formats: ["png", "jpeg"],
    response_formats: ["b64_json", "url"],
    supports_web_search: true,
    supports_watermark: true
  }
];
