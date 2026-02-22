"""
Firestore Configuration for Phase 8 WebSocket Bridge
Enables persistence and real-time syncing with Google Cloud Firestore
"""

import os
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime
from typing import Dict, Any, Optional

class FirestorePhase8:
    """Firestore integration for Phase 8 grid persistence"""
    
    def __init__(self):
        self.db = None
        self.initialized = False
    
    def initialize(self):
        """Initialize Firestore connection"""
        try:
            creds_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', 
                                   '/home/ichigo/alexandria/ADAM/phase8-firestore-key.json')
            
            if not os.path.exists(creds_path):
                print(f"⚠ Credentials not found: {creds_path}")
                return False
            
            # Initialize Firebase
            creds = credentials.Certificate(creds_path)
            firebase_admin.initialize_app(creds)
            self.db = firestore.client()
            self.initialized = True
            
            print("✅ Firestore initialized for Phase 8")
            return True
        except Exception as e:
            print(f"✗ Firestore init failed: {e}")
            return False
    
    def save_borne_state(self, borne_id: int, state: Dict[str, Any]) -> bool:
        """Save borne state to Firestore"""
        if not self.initialized:
            return False
        
        try:
            doc_ref = self.db.collection('phase8-bornes').document(f'borne_{borne_id:02d}')
            state['timestamp'] = firestore.SERVER_TIMESTAMP
            doc_ref.set(state, merge=True)
            return True
        except Exception as e:
            print(f"✗ Error saving borne {borne_id}: {e}")
            return False
    
    def save_grid_snapshot(self, grid_data: Dict[str, Any]) -> bool:
        """Save full grid snapshot"""
        if not self.initialized:
            return False
        
        try:
            doc_ref = self.db.collection('phase8-grid').document('latest-snapshot')
            grid_data['timestamp'] = firestore.SERVER_TIMESTAMP
            doc_ref.set(grid_data, merge=True)
            return True
        except Exception as e:
            print(f"✗ Error saving snapshot: {e}")
            return False
    
    def log_event(self, event_type: str, data: Dict[str, Any]) -> bool:
        """Log event to Firestore audit trail"""
        if not self.initialized:
            return False
        
        try:
            doc_ref = self.db.collection('phase8-audit').document()
            audit_entry = {
                'event_type': event_type,
                'data': data,
                'timestamp': firestore.SERVER_TIMESTAMP
            }
            doc_ref.set(audit_entry)
            return True
        except Exception as e:
            print(f"✗ Error logging event: {e}")
            return False

# Global instance
firestore_phase8 = FirestorePhase8()
