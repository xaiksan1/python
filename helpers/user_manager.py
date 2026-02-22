"""
User Management Helper for Alexandria Anima Mundi
Handles registration, authentication, and user persistence.
"""

import json
import hashlib
import uuid
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
from pydantic import BaseModel

DATA_DIR = Path("/home/ichigo/alexandria/ADAM/digital-twin-data")
USERS_FILE = DATA_DIR / "users.json"

class User(BaseModel):
    username: str
    password_hash: str
    user_id: str
    created_at: str
    role: str = "user"
    api_key: str

class UserManager:
    def __init__(self):
        self.users_file = USERS_FILE
        self._ensure_users_file()

    def _ensure_users_file(self):
        if not self.users_file.exists():
            self.users_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.users_file, 'w') as f:
                json.dump({}, f)

    def _load_users(self) -> Dict[str, Any]:
        with open(self.users_file, 'r') as f:
            return json.load(f)

    def _save_users(self, users: Dict[str, Any]):
        with open(self.users_file, 'w') as f:
            json.dump(users, f, indent=2)

    def register_user(self, username: str, password: str, role: str = "user") -> Optional[User]:
        users = self._load_users()
        if username in users:
            return None

        password_hash = hashlib.sha256(password.encode()).hexdigest()
        user_id = str(uuid.uuid4())
        api_key = f"ak_{hashlib.md5(str(uuid.uuid4()).encode()).hexdigest()[:16]}"
        
        user_data = {
            "username": username,
            "password_hash": password_hash,
            "user_id": user_id,
            "created_at": datetime.now().isoformat(),
            "role": role,
            "api_key": api_key
        }
        
        users[username] = user_data
        self._save_users(users)
        return User(**user_data)

    def authenticate_user(self, username: str, password: str) -> Optional[User]:
        users = self._load_users()
        if username not in users:
            return None
        
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        if users[username]["password_hash"] == password_hash:
            return User(**users[username])
        return None

    def get_user_by_api_key(self, api_key: str) -> Optional[User]:
        users = self._load_users()
        for u_data in users.values():
            if u_data["api_key"] == api_key:
                return User(**u_data)
        return None

user_manager = UserManager()
