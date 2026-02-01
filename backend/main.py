from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
import io
from PIL import Image
import numpy as np

app = FastAPI()

# Allow CORS for SvelteKit frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5280", "http://127.0.0.1:5280"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    return {"status": "ok"}

import cv2
import zipfile
import os
import tempfile
from typing import List, Optional

# ... (previous imports)

# Helper function for BG removal
def process_image_bg(input_image: Image.Image, model: str, alpha_matting: bool = False, af: int = 240, ab: int = 10, ae: int = 10):
    global rembg_session, transparent_remover
    
    # List of supported rembg models
    rembg_models = ["u2net", "u2netp", "u2net_human_seg", "u2net_cloth_seg", "isnet-general-use", "isnet-anime", "sam"]
    
    if model in rembg_models:
        from rembg import remove, new_session
        
        if not hasattr(app, "rembg_sessions"):
            app.rembg_sessions = {}
        
        if model not in app.rembg_sessions:
            print(f"Loading rembg model: {model}...")
            app.rembg_sessions[model] = new_session(model)
        
        current_session = app.rembg_sessions[model]
            
        img_byte_arr = io.BytesIO()
        input_image.save(img_byte_arr, format='PNG')
        img_bytes = img_byte_arr.getvalue()
        
        output_bytes = remove(
            img_bytes, 
            session=current_session,
            alpha_matting=alpha_matting,
            alpha_matting_foreground_threshold=af,
            alpha_matting_background_threshold=ab,
            alpha_matting_erode_size=ae
        )
        return Image.open(io.BytesIO(output_bytes))
        
    elif model == "transparent-background":
        from transparent_background import Remover
        
        if transparent_remover is None:
            print("Loading transparent-background model...")
            transparent_remover = Remover(mode='fast') 
            
        return transparent_remover.process(input_image)
    
    return input_image

@app.post("/remove-bg")
async def remove_background(
    file: UploadFile = File(...),
    model: str = Form("u2net"),
    alpha_matting: bool = Form(False),
    af: int = Form(240),
    ab: int = Form(10),
    ae: int = Form(10)
):
    try:
        contents = await file.read()
        input_image = Image.open(io.BytesIO(contents)).convert("RGB")
        
        output_image = process_image_bg(input_image, model, alpha_matting, af, ab, ae)
            
        img_byte_arr = io.BytesIO()
        output_image.save(img_byte_arr, format='PNG')
        return Response(content=img_byte_arr.getvalue(), media_type="image/png")
        
    except Exception as e:
        print(f"Error processing image: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/extract-frames")
async def extract_frames(
    files: List[UploadFile] = File(...), 
    directions: str = Form(...), # Number of directions (1, 4, 8)
    mapping: str = Form(...), # JSON string: {"filename.mp4": "N", ...}
    flip_mapping: str = Form("{}"), # JSON string: {"filename.mp4": true, ...}
    prefix: str = Form("sprite"), # Prefix for file naming (character/object name)
    
    # Per-slot frame ranges: {"filename.mp4": {"start": 0, "end": 100, "skip": 0}}
    frame_ranges: str = Form("{}"),
    
    # Output size options (applied during extraction, or can be done post-extraction)
    output_size: str = Form("original"), # "64", "128", "256", "512", "original", "custom"
    custom_size: int = Form(128), # Custom size value when output_size is "custom"
    
    remove_bg: bool = Form(False),
    bg_model: str = Form("u2net"),
    
    # BG Removal params
    alpha_matting: bool = Form(False),
    af: int = Form(240),
    ab: int = Form(10),
    ae: int = Form(10)
):
    import json
    import shutil
    
    try:
        file_mapping = json.loads(mapping)
        flip_info = json.loads(flip_mapping)
        ranges_info = json.loads(frame_ranges)
        directions_count = int(directions)
        
        # Sanitize prefix (remove spaces, special chars)
        safe_prefix = "".join(c for c in prefix if c.isalnum() or c in "_-").lower()
        if not safe_prefix:
            safe_prefix = "sprite"
        
        # Determine target size
        target_size = None
        if output_size != "original":
            if output_size == "custom":
                target_size = max(16, min(custom_size, 2048))  # Clamp between 16 and 2048
            else:
                target_size = int(output_size)
        
        # Create a temporary directory for processing
        with tempfile.TemporaryDirectory() as temp_dir:
            output_zip_path = os.path.join(temp_dir, "frames.zip")
            
            with zipfile.ZipFile(output_zip_path, 'w') as zipf:
                
                for file in files:
                    direction = file_mapping.get(file.filename, "Unknown")
                    should_flip = flip_info.get(file.filename, False)
                    
                    # Get per-slot frame range (or use defaults)
                    slot_range = ranges_info.get(file.filename, {})
                    start_frame = slot_range.get("start", 0)
                    end_frame = slot_range.get("end", 10000)
                    skip_frames = slot_range.get("skip", 0)
                    
                    # Save uploaded video to temp file
                    temp_video_path = os.path.join(temp_dir, file.filename)
                    with open(temp_video_path, "wb") as buffer:
                        shutil.copyfileobj(file.file, buffer)
                    
                    # Process video
                    cap = cv2.VideoCapture(temp_video_path)
                    frame_count = 0
                    saved_count = 0
                    
                    while True:
                        ret, frame = cap.read()
                        if not ret:
                            break
                        
                        if frame_count < start_frame:
                            frame_count += 1
                            continue
                            
                        if frame_count > end_frame:
                            break
                            
                        if (frame_count - start_frame) % (skip_frames + 1) != 0:
                            frame_count += 1
                            continue
                        
                        # Apply horizontal flip if requested
                        if should_flip:
                            frame = cv2.flip(frame, 1)
                        
                        # Convert BGR to RGB
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        pil_image = Image.fromarray(frame_rgb)
                        
                        # Remove BG if requested
                        if remove_bg:
                            pil_image = process_image_bg(pil_image, bg_model, alpha_matting, af, ab, ae)
                        
                        # Resize if target size is specified
                        if target_size is not None:
                            pil_image = pil_image.resize((target_size, target_size), Image.Resampling.LANCZOS)
                        
                        # Save frame to bytes
                        img_byte_arr = io.BytesIO()
                        pil_image.save(img_byte_arr, format='PNG')
                        
                        # Add to zip with game-ready naming
                        # Format: prefix_direction_number.png (or prefix_number.png for 1 direction)
                        if directions_count == 1:
                            zip_filename = f"{safe_prefix}_{saved_count:03d}.png"
                        else:
                            zip_filename = f"{safe_prefix}_{direction}_{saved_count:03d}.png"
                        zipf.writestr(zip_filename, img_byte_arr.getvalue())
                        
                        saved_count += 1
                        frame_count += 1
                    
                    cap.release()
            
            # Read the zip file to return it
            with open(output_zip_path, "rb") as f:
                zip_content = f.read()
                
            return Response(
                content=zip_content, 
                media_type="application/zip",
                headers={"Content-Disposition": f"attachment; filename={safe_prefix}_frames.zip"}
            )
            
    except Exception as e:
        print(f"Error extracting frames: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/resize-frames")
async def resize_frames(
    file: UploadFile = File(...),  # ZIP with original frames
    output_size: int = Form(128),  # Target size (e.g., 64, 128, 256, 512)
    aspect_ratio: str = Form("1:1"),  # Aspect ratio for cropping: "1:1", "4:3", "16:9", "original"
    prefix: str = Form("sprite")   # Prefix for naming
):
    """Resize all frames in a ZIP file to the specified size with auto-crop to aspect ratio."""
    import shutil
    
    try:
        # Sanitize prefix
        safe_prefix = "".join(c for c in prefix if c.isalnum() or c in "_-").lower() or "sprite"
        target_size = max(16, min(output_size, 2048))
        
        # Parse aspect ratio
        ar_map = {
            "1:1": 1.0,
            "4:3": 4/3,
            "16:9": 16/9,
            "3:2": 3/2,
            "9:16": 9/16,
        }
        target_ar = ar_map.get(aspect_ratio, 1.0)  # Default to 1:1 for games
        
        with tempfile.TemporaryDirectory() as temp_dir:
            # Save uploaded ZIP
            input_zip_path = os.path.join(temp_dir, "input.zip")
            with open(input_zip_path, "wb") as f:
                shutil.copyfileobj(file.file, f)
            
            output_zip_path = os.path.join(temp_dir, "resized.zip")
            original_size_info = None
            
            with zipfile.ZipFile(input_zip_path, 'r') as zip_in:
                with zipfile.ZipFile(output_zip_path, 'w') as zip_out:
                    for filename in zip_in.namelist():
                        if filename.endswith('.png'):
                            # Read original image
                            img_bytes = zip_in.read(filename)
                            pil_image = Image.open(io.BytesIO(img_bytes))
                            
                            # Store original size from first image
                            if original_size_info is None:
                                original_size_info = f"{pil_image.width}x{pil_image.height}"
                            
                            # Calculate crop to match target aspect ratio
                            img_w, img_h = pil_image.size
                            img_ar = img_w / img_h
                            
                            if aspect_ratio != "original":
                                if img_ar > target_ar:
                                    # Image is wider than target, crop width
                                    new_w = int(img_h * target_ar)
                                    new_h = img_h
                                    left = (img_w - new_w) // 2
                                    top = 0
                                else:
                                    # Image is taller than target, crop height
                                    new_w = img_w
                                    new_h = int(img_w / target_ar)
                                    left = 0
                                    top = (img_h - new_h) // 2
                                
                                # Crop to aspect ratio
                                pil_image = pil_image.crop((left, top, left + new_w, top + new_h))
                            
                            # Calculate output dimensions based on aspect ratio
                            if target_ar == 1.0:
                                out_w = out_h = target_size
                            elif target_ar > 1:
                                out_w = target_size
                                out_h = int(target_size / target_ar)
                            else:
                                out_h = target_size
                                out_w = int(target_size * target_ar)
                            
                            # Resize
                            resized = pil_image.resize((out_w, out_h), Image.Resampling.LANCZOS)
                            
                            # Create new filename with size suffix
                            # lola_N_001.png -> lola_64_N_001.png
                            parts = filename.rsplit('.', 1)
                            name_parts = parts[0].split('_')
                            if len(name_parts) >= 2:
                                # Insert size after prefix: prefix_size_rest
                                new_name = f"{name_parts[0]}_{target_size}px_{'_'.join(name_parts[1:])}.png"
                            else:
                                new_name = f"{parts[0]}_{target_size}px.png"
                            
                            # Save to new ZIP
                            img_byte_arr = io.BytesIO()
                            resized.save(img_byte_arr, format='PNG')
                            zip_out.writestr(new_name, img_byte_arr.getvalue())
            
            # Return resized ZIP
            with open(output_zip_path, "rb") as f:
                zip_content = f.read()
            
            return Response(
                content=zip_content,
                media_type="application/zip",
                headers={
                    "Content-Disposition": f"attachment; filename={safe_prefix}_{target_size}px_frames.zip",
                    "X-Original-Size": original_size_info or "unknown"
                }
            )
            
    except Exception as e:
        print(f"Error resizing frames: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))



# ... (previous imports)

import json
import requests
import random
import time
import websocket # You might need to install websocket-client if you want real-time status, but polling is fine for now.
# We'll use simple polling with requests for simplicity and robustness.

# ... (previous code)

# ComfyUI Configuration
COMFYUI_URL = "http://127.0.0.1:8188"
WORKFLOW_FILE = "image_z_image_turbo.json"

def load_workflow():
    if os.path.exists(WORKFLOW_FILE):
        with open(WORKFLOW_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return None

def queue_prompt(workflow):
    p = {"prompt": workflow}
    data = json.dumps(p).encode('utf-8')
    try:
        req = requests.post(f"{COMFYUI_URL}/prompt", data=data)
        return req.json()
    except Exception as e:
        print(f"Error queuing prompt: {e}")
        return None

def get_history(prompt_id):
    try:
        req = requests.get(f"{COMFYUI_URL}/history/{prompt_id}")
        return req.json()
    except Exception as e:
        return None

def get_image(filename, subfolder, folder_type):
    try:
        data = {"filename": filename, "subfolder": subfolder, "type": folder_type}
        req = requests.get(f"{COMFYUI_URL}/view", params=data)
        return req.content
    except Exception as e:
        return None

@app.get("/list-models")
async def list_models():
    try:
        # Fetch object info from ComfyUI to get available UNET models (Load Diffusion Model)
        req = requests.get(f"{COMFYUI_URL}/object_info/UNETLoader")
        
        if req.status_code == 200:
            info = req.json()
            # The structure is info['UNETLoader']['input']['required']['unet_name'][0]
            node_info = list(info.values())[0]
            models = node_info['input']['required']['unet_name'][0]
            return {"models": models}
            
        return {"models": []}
    except Exception as e:
        print(f"Error fetching models: {e}")
        return {"models": []}

@app.post("/generate-image")
async def generate_image(
    prompt: str = Form(...),
    aspect_ratio: str = Form("1:1"), # 1:1, 16:9, 9:16
    seed: int = Form(None),
    model: str = Form(None)
):
    workflow = load_workflow()
    if not workflow:
        raise HTTPException(status_code=500, detail="Workflow file not found")
    
    # 1. Modify Workflow
    # Node 45: Prompt
    if "45" in workflow:
        workflow["45"]["inputs"]["text"] = prompt
        
    # Node 40: VAE / Checkpoint (Wait, your JSON uses UNETLoader (46) and CLIPLoader (39) separately)
    # But usually users want to switch the main Checkpoint.
    # Let's check if there is a CheckpointLoader in the workflow or if we need to swap UNET/CLIP.
    # Looking at your provided JSON:
    # "46": UNETLoader -> "unet_name": "zImage_turbo.safetensors"
    # "39": CLIPLoader -> "clip_name": "zImage_textEncoder.safetensors"
    # "40": VAELoader -> "vae_name": "zImageTurboVAE_v10.safetensors"
    
    # If the user selects a standard checkpoint (like .safetensors), we usually use a CheckpointLoaderSimple.
    # However, your workflow is specialized with separate loaders.
    # IF you want to support standard checkpoints, we might need to replace nodes 39, 46, 40 with a single CheckpointLoaderSimple?
    # OR, if the 'model' selected is just a UNET, we update node 46.
    
    # For now, let's assume if 'model' is passed, we try to find a CheckpointLoader or update UNET if it matches.
    # Since your workflow is specific (Turbo), swapping to a standard SDXL checkpoint might break if the nodes expect separate components.
    
    # BUT, if you want to expose "Models" from ComfyUI, those are usually full checkpoints.
    # Let's try to inject a CheckpointLoaderSimple if it doesn't exist, or update if it does.
    # Given your workflow is complex/custom, simply swapping a filename might not work if the architecture differs.
    
    # STRATEGY: If 'model' is provided, we assume it's a full checkpoint.
    # We need to see if your workflow HAS a CheckpointLoader.
    # Your provided JSON does NOT have a CheckpointLoader. It has UNETLoader.
    
    # If the user wants to use the models found in ComfyUI (which are checkpoints), 
    # we should probably use a simpler workflow OR you need to tell me if you want to swap the UNET only.
    
    # Let's assume for this step we just update the UNET name if the user selects one, 
    # BUT standard checkpoints contain UNET+CLIP+VAE.
    # If you select a checkpoint in the UI, we can't just feed it to UNETLoader.
    
    # Hack: If you really want to switch base models, we might need a different workflow template 
    # or we modify this one to use CheckpointLoaderSimple instead of the 3 separate loaders.
    
    # Let's try to find a CheckpointLoaderSimple. If not found, we warn or try to update UNET.
    # For now, I will add the logic to update "46" (UNET) if the model name ends with .safetensors, 
    # but be warned: loading a full checkpoint into UNETLoader might fail or work depending on ComfyUI.
    
    # Actually, standard ComfyUI usage: CheckpointLoaderSimple outputs MODEL, CLIP, VAE.
    # Your workflow: UNETLoader outputs MODEL. CLIPLoader outputs CLIP. VAELoader outputs VAE.
    # To support standard checkpoints, we should replace these 3 nodes with 1 CheckpointLoaderSimple.
    
    # Let's do a smart replacement if 'model' is passed.
    if model:
        # Check if we can swap to CheckpointLoaderSimple
        # We need to find who uses the outputs of 46, 39, 40.
        # 46 (UNET) -> used by 47 (ModelSamplingAuraFlow)
        # 39 (CLIP) -> used by 45 (CLIPTextEncode)
        # 40 (VAE) -> used by 43 (VAEDecode)
        
        # If we insert a CheckpointLoaderSimple (let's call it ID "999"),
        # we need to re-route 47, 45, 43 to use "999".
        
        # This is risky to do blindly. 
        # For now, I will just log that model switching on this specific custom workflow might be tricky 
        # unless the 'model' you select is specifically a UNET file.
        # If you select a full checkpoint, we might need a standard SDXL workflow instead of this Turbo one.
        
        # Let's just try updating UNETLoader for now, assuming you might have other UNETs.
        if "46" in workflow:
            workflow["46"]["inputs"]["unet_name"] = model
            
    # Node 44: Seed
    if seed is None:
        seed = random.randint(1, 1000000000000)
    
    if "44" in workflow:
        workflow["44"]["inputs"]["seed"] = seed
        
    # Node 41: Resolution
    width, height = 1024, 1024
    if aspect_ratio == "16:9":
        width, height = 1280, 720
    elif aspect_ratio == "9:16":
        width, height = 720, 1280
        
    if "41" in workflow:
        workflow["41"]["inputs"]["width"] = width
        workflow["41"]["inputs"]["height"] = height

    # 2. Send to ComfyUI
    response = queue_prompt(workflow)
    if not response or "prompt_id" not in response:
        raise HTTPException(status_code=502, detail="Failed to connect to ComfyUI. Is it running on port 8188?")
        
    prompt_id = response["prompt_id"]
    print(f"ComfyUI Prompt ID: {prompt_id}")
    
    # 3. Poll for completion
    # This is a simple blocking poll. For production, use WebSockets or async background tasks.
    # Since this is a local tool, blocking for 10-20s is acceptable.
    timeout = 300 # seconds (increased for large model loading)
    start_time = time.time()
    
    while True:
        if time.time() - start_time > timeout:
            raise HTTPException(status_code=504, detail="Generation timed out. The model might be taking too long to load.")
            
        history = get_history(prompt_id)
        if history and prompt_id in history:
            # Completed
            outputs = history[prompt_id].get("outputs", {})
            # Find the SaveImage node output (Node 9)
            if "9" in outputs:
                images = outputs["9"].get("images", [])
                if images:
                    img_data = images[0]
                    filename = img_data["filename"]
                    subfolder = img_data["subfolder"]
                    folder_type = img_data["type"]
                    
                    # Fetch the actual image data
                    image_content = get_image(filename, subfolder, folder_type)
                    if image_content:
                        return Response(content=image_content, media_type="image/png")
            
            break
        
        time.sleep(1)
        
    raise HTTPException(status_code=500, detail="Generation failed or no image returned")

# ... (previous imports)
from database import db
from fastapi.staticfiles import StaticFiles

# Initialize DB
db.init_db()

# Mount user_data folder to serve images
app.mount("/files", StaticFiles(directory="user_data/files"), name="files")

# ... (existing endpoints)

# --- Persistence API ---

@app.get("/projects")
async def get_projects():
    return db.list_projects()

@app.post("/projects")
async def create_project(name: str = Form(...), description: str = Form("")):
    pid = db.create_project(name, description)
    return {"id": pid, "name": name}

@app.get("/projects/{project_id}/albums")
async def get_albums(project_id: int):
    return db.list_albums(project_id)

@app.post("/projects/{project_id}/albums")
async def create_album(project_id: int, name: str = Form(...), description: str = Form("")):
    aid = db.create_album(project_id, name, description)
    return {"id": aid, "name": name}

@app.get("/projects/{project_id}/assets")
async def get_assets(project_id: int, album_id: Optional[int] = None):
    return db.list_assets(project_id, album_id)

@app.post("/save-asset")
async def save_asset_endpoint(
    project_id: int = Form(...),
    album_id: Optional[int] = Form(None),
    asset_type: str = Form(...), # image, video, etc
    file: UploadFile = File(...),
    metadata: str = Form("{}") # JSON string
):
    import json
    try:
        content = await file.read()
        meta = json.loads(metadata)
        asset_id = db.save_asset(project_id, album_id, asset_type, file.filename, content, meta)
        return {"id": asset_id, "status": "saved"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/assets/{asset_id}")
async def delete_asset_endpoint(asset_id: int):
    success = db.delete_asset(asset_id)
    if not success:
        raise HTTPException(status_code=404, detail="Asset not found")
    return {"status": "deleted"}


# --- New Gallery Organization Endpoints ---

@app.delete("/projects/{project_id}")
async def delete_project_endpoint(project_id: int):
    """Delete a project and all its albums and assets."""
    success = db.delete_project(project_id)
    if not success:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"status": "deleted"}


@app.delete("/albums/{album_id}")
async def delete_album_endpoint(album_id: int):
    """Delete an album and all its assets."""
    success = db.delete_album(album_id)
    if not success:
        raise HTTPException(status_code=404, detail="Album not found")
    return {"status": "deleted"}


@app.post("/assets/duplicate")
async def duplicate_assets_endpoint(asset_ids: List[int] = Form(...)):
    """Duplicate one or more assets."""
    new_ids = db.bulk_duplicate_assets(asset_ids)
    return {"status": "duplicated", "new_asset_ids": new_ids, "count": len(new_ids)}


@app.patch("/assets/move")
async def move_assets_endpoint(
    asset_ids: List[int] = Form(...),
    target_album_id: Optional[int] = Form(None)
):
    """Move assets to a different album. target_album_id=null means root."""
    affected = db.move_assets(asset_ids, target_album_id)
    return {"status": "moved", "count": affected}


@app.delete("/assets/bulk")
async def bulk_delete_assets_endpoint(asset_ids: List[int] = Form(...)):
    """Delete multiple assets at once."""
    deleted = db.bulk_delete_assets(asset_ids)
    return {"status": "deleted", "count": deleted}


@app.get("/assets/{asset_id}")
async def get_asset_endpoint(asset_id: int):
    """Get a single asset by ID."""
    asset = db.get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8280)
