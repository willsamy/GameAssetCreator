import sqlite3
import json
import os
from datetime import datetime
from typing import Optional, List, Dict, Any

DB_PATH = "user_data/assets.db"
STORAGE_ROOT = "user_data/files"

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    os.makedirs(STORAGE_ROOT, exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Projects Table
    c.execute('''CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        created_at TEXT,
        updated_at TEXT
    )''')
    
    # Albums Table
    c.execute('''CREATE TABLE IF NOT EXISTS albums (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER,
        name TEXT NOT NULL,
        description TEXT,
        created_at TEXT,
        FOREIGN KEY (project_id) REFERENCES projects (id)
    )''')
    
    # Assets Table
    c.execute('''CREATE TABLE IF NOT EXISTS assets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER,
        album_id INTEGER,
        type TEXT, -- 'image', 'video', 'spritesheet', 'archive'
        filename TEXT NOT NULL,
        path TEXT NOT NULL,
        thumbnail_path TEXT,
        metadata TEXT, -- JSON string
        created_at TEXT,
        FOREIGN KEY (project_id) REFERENCES projects (id),
        FOREIGN KEY (album_id) REFERENCES albums (id)
    )''')
    
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# --- CRUD Operations ---

def create_project(name: str, description: str = ""):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute(
        "INSERT INTO projects (name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (name, description, now, now)
    )
    project_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    # Create directory
    os.makedirs(os.path.join(STORAGE_ROOT, str(project_id)), exist_ok=True)
    return project_id

def list_projects():
    conn = get_db_connection()
    projects = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
    conn.close()
    return [dict(p) for p in projects]

def create_album(project_id: int, name: str, description: str = ""):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute(
        "INSERT INTO albums (project_id, name, description, created_at) VALUES (?, ?, ?, ?)",
        (project_id, name, description, now)
    )
    album_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return album_id

def list_albums(project_id: int):
    conn = get_db_connection()
    albums = conn.execute("SELECT * FROM albums WHERE project_id = ?", (project_id,)).fetchall()
    conn.close()
    return [dict(a) for a in albums]

def save_asset(project_id: int, album_id: Optional[int], asset_type: str, filename: str, file_content: bytes, metadata: Dict[str, Any] = {}):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    
    # 1. Save File
    project_dir = os.path.join(STORAGE_ROOT, str(project_id))
    os.makedirs(project_dir, exist_ok=True)
    
    # Unique filename to prevent overwrite
    unique_name = f"{int(datetime.now().timestamp())}_{filename}"
    file_path = os.path.join(project_dir, unique_name)
    
    with open(file_path, "wb") as f:
        f.write(file_content)
        
    # Relative path for DB
    rel_path = os.path.join(str(project_id), unique_name).replace("\\", "/")
    
    # 2. Save DB Entry
    cursor.execute(
        '''INSERT INTO assets (project_id, album_id, type, filename, path, metadata, created_at) 
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (project_id, album_id, asset_type, filename, rel_path, json.dumps(metadata), now)
    )
    asset_id = cursor.lastrowid
    
    # Update project timestamp
    cursor.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))
    
    conn.commit()
    conn.close()
    return asset_id

def list_assets(project_id: int, album_id: Optional[int] = None):
    conn = get_db_connection()
    query = "SELECT * FROM assets WHERE project_id = ?"
    params = [project_id]
    
    if album_id:
        query += " AND album_id = ?"
        params.append(album_id)
        
    query += " ORDER BY created_at DESC"
    
    assets = conn.execute(query, params).fetchall()
    conn.close()
    
    results = []
    for asset in assets:
        d = dict(asset)
        if d['metadata']:
            d['metadata'] = json.loads(d['metadata'])
        results.append(d)
    return results

def delete_asset(asset_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get file path first
    asset = cursor.execute("SELECT path FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if asset:
        full_path = os.path.join(STORAGE_ROOT, asset['path'])
        if os.path.exists(full_path):
            try:
                os.remove(full_path)
            except OSError:
                pass # File might be gone already
                
        cursor.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        conn.commit()
        conn.close()
        return True
    
    conn.close()
    return False


def delete_project(project_id: int):
    """Delete a project and all its albums and assets."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get all assets to delete files
    assets = cursor.execute("SELECT path FROM assets WHERE project_id = ?", (project_id,)).fetchall()
    for asset in assets:
        full_path = os.path.join(STORAGE_ROOT, asset['path'])
        if os.path.exists(full_path):
            try:
                os.remove(full_path)
            except OSError:
                pass
    
    # Delete all assets, albums, and project
    cursor.execute("DELETE FROM assets WHERE project_id = ?", (project_id,))
    cursor.execute("DELETE FROM albums WHERE project_id = ?", (project_id,))
    cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    
    # Try to remove project directory
    project_dir = os.path.join(STORAGE_ROOT, str(project_id))
    if os.path.exists(project_dir):
        try:
            import shutil
            shutil.rmtree(project_dir)
        except OSError:
            pass
    
    conn.commit()
    conn.close()
    return True


def delete_album(album_id: int):
    """Delete an album and optionally its assets."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get all assets in album to delete files
    assets = cursor.execute("SELECT path FROM assets WHERE album_id = ?", (album_id,)).fetchall()
    for asset in assets:
        full_path = os.path.join(STORAGE_ROOT, asset['path'])
        if os.path.exists(full_path):
            try:
                os.remove(full_path)
            except OSError:
                pass
    
    # Delete assets and album
    cursor.execute("DELETE FROM assets WHERE album_id = ?", (album_id,))
    cursor.execute("DELETE FROM albums WHERE id = ?", (album_id,))
    
    conn.commit()
    conn.close()
    return True


def duplicate_asset(asset_id: int) -> Optional[int]:
    """Duplicate an asset (file and DB entry)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    asset = cursor.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if not asset:
        conn.close()
        return None
    
    asset = dict(asset)
    now = datetime.now().isoformat()
    
    # Copy file
    old_path = os.path.join(STORAGE_ROOT, asset['path'])
    if os.path.exists(old_path):
        # Create new filename
        base, ext = os.path.splitext(asset['filename'])
        new_filename = f"{base}_copy{ext}"
        unique_name = f"{int(datetime.now().timestamp())}_{new_filename}"
        new_path = os.path.join(STORAGE_ROOT, str(asset['project_id']), unique_name)
        
        import shutil
        shutil.copy2(old_path, new_path)
        
        rel_path = os.path.join(str(asset['project_id']), unique_name).replace("\\", "/")
        
        # Create new DB entry
        cursor.execute(
            '''INSERT INTO assets (project_id, album_id, type, filename, path, metadata, created_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?)''',
            (asset['project_id'], asset['album_id'], asset['type'], new_filename, rel_path, asset['metadata'], now)
        )
        new_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return new_id
    
    conn.close()
    return None


def bulk_duplicate_assets(asset_ids: List[int]) -> List[int]:
    """Duplicate multiple assets."""
    new_ids = []
    for asset_id in asset_ids:
        new_id = duplicate_asset(asset_id)
        if new_id:
            new_ids.append(new_id)
    return new_ids


def move_assets(asset_ids: List[int], target_album_id: Optional[int]) -> int:
    """Move multiple assets to a different album. target_album_id=None means root."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    placeholders = ",".join("?" * len(asset_ids))
    cursor.execute(
        f"UPDATE assets SET album_id = ? WHERE id IN ({placeholders})",
        [target_album_id] + asset_ids
    )
    
    affected = cursor.rowcount
    conn.commit()
    conn.close()
    return affected


def bulk_delete_assets(asset_ids: List[int]) -> int:
    """Delete multiple assets."""
    deleted = 0
    for asset_id in asset_ids:
        if delete_asset(asset_id):
            deleted += 1
    return deleted


def get_asset(asset_id: int) -> Optional[Dict[str, Any]]:
    """Get a single asset by ID."""
    conn = get_db_connection()
    asset = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
    conn.close()
    if asset:
        d = dict(asset)
        if d['metadata']:
            d['metadata'] = json.loads(d['metadata'])
        return d
    return None
