import torch
from PIL import Image
from transformers import (
    CLIPProcessor,
    CLIPModel,
    BlipProcessor,
    BlipForConditionalGeneration,
    AutoImageProcessor,
    AutoModel,
)

from pipeline.gpu_manager import get_device, clear_memory


clip_model_name = "openai/clip-vit-large-patch14"
clip_vector_size = 768
blip_model_name = "Salesforce/blip-image-captioning-large"
dino_model_name = "facebook/dinov2-small"
dino_vector_size = 384


class ImageParser:

    def __init__(self):
        self.device = get_device()
        self.clip_model = None
        self.clip_processor = None
        self.blip_model = None
        self.blip_processor = None
        self.dino_model = None
        self.dino_processor = None
        self._load_clip()
        self._load_blip()
        self._load_dino()

    def _move_inputs(self, inputs):
        moved = {k: v.to(self.device) for k, v in inputs.items()}
        if self.device == "cuda" and "pixel_values" in moved:
            moved["pixel_values"] = moved["pixel_values"].half()
        return moved

    def _load_clip(self):
        print("loading CLIP model:", clip_model_name)
        try:
            self.clip_processor = CLIPProcessor.from_pretrained(clip_model_name)
            self.clip_model = CLIPModel.from_pretrained(clip_model_name).to(self.device)
            if self.device == "cuda":
                self.clip_model = self.clip_model.half()
            self.clip_model.eval()
            print("CLIP model loaded on:", self.device, "| vector size:", clip_vector_size)
        except Exception as exc:
            print("CLIP load error:", exc)

    def _load_blip(self):
        print("loading BLIP captioning model:", blip_model_name)
        try:
            self.blip_processor = BlipProcessor.from_pretrained(blip_model_name)
            self.blip_model = BlipForConditionalGeneration.from_pretrained(blip_model_name).to(self.device)
            if self.device == "cuda":
                self.blip_model = self.blip_model.half()
            self.blip_model.eval()
            print("BLIP model loaded on:", self.device)
        except Exception as exc:
            print("BLIP load error:", exc)

    def _load_dino(self):
        print("loading DINOv2 structural model:", dino_model_name)
        try:
            self.dino_processor = AutoImageProcessor.from_pretrained(dino_model_name)
            self.dino_model = AutoModel.from_pretrained(dino_model_name).to(self.device)
            if self.device == "cuda":
                self.dino_model = self.dino_model.half()
            self.dino_model.eval()
            print("DINOv2 model loaded on:", self.device, "| vector size:", dino_vector_size)
        except Exception as exc:
            print("DINOv2 load error:", exc)

    def get_vector_from_pil(self, pil_image, label):
        if self.clip_model is None:
            return None, None, "CLIP model not loaded"
        try:
            rgb_image = pil_image.convert("RGB")
            inputs = self.clip_processor(images=rgb_image, return_tensors="pt")
            inputs = self._move_inputs(inputs)

            with torch.inference_mode():
                vision_outputs = self.clip_model.vision_model(**inputs)
                pooled = vision_outputs.pooler_output
                projected = self.clip_model.visual_projection(pooled)

            projected = projected.float()
            normalized = projected / projected.norm(p=2, dim=-1, keepdim=True)
            semantic_vector = normalized.cpu().numpy().flatten().tolist()

            structural_vector = self.get_structural_vector(pil_image)

            return semantic_vector, structural_vector, "success"

        except Exception as error:
            print("get_vector_from_pil error on:", label, "->", error)
            return None, None, str(error)

        finally:
            clear_memory(self.device)

    def get_structural_vector(self, pil_image):
        if self.dino_model is None:
            return None
        try:
            rgb_image = pil_image.convert("RGB")
            inputs = self.dino_processor(images=rgb_image, return_tensors="pt")
            inputs = self._move_inputs(inputs)

            with torch.inference_mode():
                outputs = self.dino_model(**inputs)
                cls_token = outputs.last_hidden_state[:, 0, :]

            cls_token = cls_token.float()
            normalized = cls_token / cls_token.norm(p=2, dim=-1, keepdim=True)
            structural_vector = normalized.cpu().numpy().flatten().tolist()

            return structural_vector

        except Exception as error:
            print("get_structural_vector error:", error)
            return None

        finally:
            clear_memory(self.device)

    def get_text_vector(self, query_text):
        if self.clip_model is None:
            return None, "CLIP model not loaded"
        try:
            inputs = self.clip_processor(
                text=[query_text], return_tensors="pt", padding=True, truncation=True
            )
            inputs = self._move_inputs(inputs)

            with torch.inference_mode():
                text_outputs = self.clip_model.text_model(**inputs)
                pooled = text_outputs.pooler_output
                projected = self.clip_model.text_projection(pooled)

            projected = projected.float()
            normalized = projected / projected.norm(p=2, dim=-1, keepdim=True)
            vector_list = normalized.cpu().numpy().flatten().tolist()

            return vector_list, "success"

        except Exception as error:
            print("get_text_vector error:", error)
            return None, str(error)

        finally:
            clear_memory(self.device)

    def get_image_description(self, pil_image):
        if self.blip_model is None:
            return "architecture interior"
        try:
            rgb_image = pil_image.convert("RGB")
            text_prompt = "a photograph of"

            inputs = self.blip_processor(
                images=rgb_image, text=text_prompt, return_tensors="pt"
            )
            inputs = self._move_inputs(inputs)

            with torch.inference_mode():
                generated_ids = self.blip_model.generate(
                    **inputs, max_new_tokens=50, num_beams=5, early_stopping=True
                )

            caption = self.blip_processor.decode(generated_ids[0], skip_special_tokens=True)

            prefix = "a photograph of"
            if caption.lower().startswith(prefix):
                caption = caption[len(prefix):].strip()

            return caption if caption else "architecture interior"

        except Exception as error:
            print("BLIP description error:", error)
            return "architecture interior"

        finally:
            clear_memory(self.device)
