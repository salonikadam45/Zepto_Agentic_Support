from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import csv
import os
from engine import get_active_tickets, simulate_next_ticket

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class LogRequest(BaseModel):
    ticket_id: str
    action_taken: str
    confidence: float

@app.get("/api/tickets")
def get_tickets():
    tickets = get_active_tickets()
    auto_resolved = [t for t in tickets if t.get('is_auto')]
    needs_human = [t for t in tickets if not t.get('is_auto')]
    return {"auto_resolved": auto_resolved, "needs_human": needs_human}

@app.get("/api/stream")
def stream_next_ticket():
    ticket = simulate_next_ticket()
    return ticket

@app.post("/api/log")
def log_action(log_data: LogRequest):
    # Logs human decisions back into a CSV for future training
    log_file = os.path.join(os.path.dirname(__file__), "../sample_data/agent_logs.csv")
    file_exists = os.path.isfile(log_file)
    
    with open(log_file, mode='a', newline='') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["ticket_id", "action_taken", "confidence"])
        writer.writerow([log_data.ticket_id, log_data.action_taken, log_data.confidence])
        
    return {"status": "success"}