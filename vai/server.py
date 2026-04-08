import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
import uuid
import torch
from flask import Flask, request, jsonify, url_for
from flask_cors import CORS
from diffusers import StableDiffusionPipeline
import logging

app = Flask(__name__)
# Enable CORS for all routes
CORS(app)

# Ensure static folder exists
os.makedirs(os.path.join(app.root_path, 'static'), exist_ok=True)

# Set logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Global SD Pipeline initialization
# Device selection
device = "cuda" if torch.cuda.is_available() else "cpu"
dtype = torch.float16 if torch.cuda.is_available() else torch.float32

logger.info(f"Loading Stable Diffusion v1.5 on {device}...")
try:
    pipe = StableDiffusionPipeline.from_pretrained(
        "runwayml/stable-diffusion-v1-5", 
        torch_dtype=dtype,
        safety_checker=None  # Can be enabled based on preference
    )
    pipe = pipe.to(device)
    logger.info("Stable Diffusion loaded successfully.")
except Exception as e:
    logger.error(f"Failed to load pipeline: {e}")
    pipe = None

@app.route('/generate', methods=['POST'])
def generate():
    if pipe is None:
        return jsonify({"status": "error", "message": "Model failed to load"}), 500

    data = request.get_json()
    if not data or 'prompt' not in data:
        return jsonify({"status": "error", "message": "Missing 'prompt' in request"}), 400

    base_prompt = data['prompt'][:200]
    
    # 4 variation prompts
    prompts = [
        f"Professional fashion photography, full length female mannequin, white studio background, soft studio lighting, fashion editorial style, full body front facing, 4K, {base_prompt}",
        f"Extreme close-up embroidery, Highly detailed, studio lighting, exact same color and pattern as full outfit, {base_prompt}",
        f"Fabric texture macro shot, Highly detailed, studio lighting, exact same fabric texture and color, {base_prompt}",
        f"Back design view, Professional fashion photography, full length female mannequin from behind, white studio background, fashion editorial style, 4K, {base_prompt}"
    ]

    image_urls = []
    
    try:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            
        # We can either batch generate or loop. Loop is safer for lower VRAM.
        for idx, p in enumerate(prompts):
            logger.info(f"Generating image {idx+1}/{len(prompts)} for prompt: {p}")
            
            # Generate the image safely
            clean_p = p.strip() if p else ""
            with torch.no_grad():
                image = pipe(
                    prompt=clean_p, 
                    num_inference_steps=25, 
                    guidance_scale=7.5
                ).images[0]
            
            # Save the image
            filename = f"{uuid.uuid4().hex}.png"
            filepath = os.path.join(app.root_path, 'static', filename)
            image.save(filepath)
            
            # Construct URL
            url = f"http://127.0.0.1:5000/static/{filename}"
            image_urls.append(url)
            
        return jsonify({
            "status": "success",
            "images": image_urls
        })
        
    except Exception as e:
        logger.error(f"Error during generation: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    logger.info("Starting Flask server on http://127.0.0.1:5000")
    app.run(host='127.0.0.1', port=5000, debug=False)
