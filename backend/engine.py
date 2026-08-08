import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import os
import datetime

# 1. Load Data
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "../sample_data")
LOG_FILE = os.path.join(BASE_DIR, "decisions.log")

resolved_tickets = pd.read_csv(os.path.join(DATA_DIR, "RESOLV~1.CSV"))
new_tickets = pd.read_csv(os.path.join(DATA_DIR, "NEW_TI~1.CSV"))
orders_context = pd.read_csv(os.path.join(DATA_DIR, "ORDERS~1.CSV"))

# Merge to get order status and value
incoming_data = pd.merge(new_tickets, orders_context, on="order_id", how="left")

# 2. Setup TF-IDF Vectorizer
vectorizer = TfidfVectorizer(stop_words='english')
tfidf_matrix_history = vectorizer.fit_transform(resolved_tickets['description'].fillna(''))

# In-memory Simulation State
ACTIVE_TICKETS = []
CURRENT_STREAM_INDEX = 5

def log_decision(message):
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    formatted_msg = f"[{timestamp}] {message}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(formatted_msg)
    except Exception as e:
        print(f"Error writing to log file: {e}")

def process_ticket_by_row(idx, row):
    # Vectorize single new ticket
    new_ticket_vec = vectorizer.transform([str(row['description'])])
    similarities = cosine_similarity(new_ticket_vec, tfidf_matrix_history)[0]
    
    # Get top 3 precedents for this specific ticket
    top_3_indices = similarities.argsort()[-3:][::-1]
    precedents = resolved_tickets.iloc[top_3_indices]
    avg_confidence = float(similarities[top_3_indices].mean())
    
    # Check Business Rules
    actions = precedents['resolution_action'].tolist()
    actions_agree = len(set(actions)) == 1
    suggested_action = actions[0] if actions_agree else "escalation"
    
    status = str(row.get('delivery_status', '')).lower()
    value = float(row.get('value_inr', 0))
    
    # Sentiment Analysis (Angry Customer Detection)
    text_upper = str(row['description']).upper()
    angry_keywords = ['WORST', 'TERRIBLE', 'RUINED', 'STOLE', 'HORRIBLE', 'ANGRY', 'UNACCEPTABLE', 'REFUND NOW']
    has_angry_words = any(keyword in text_upper for keyword in angry_keywords)
    is_yelling = text_upper.count('!') >= 3
    sentiment = 'negative' if (has_angry_words or is_yelling) else 'neutral'
    
    # Calculate Refund Amount (Rule 3 validation check)
    refund_amount = 0
    if suggested_action == 'full_refund':
        refund_amount = value
    elif suggested_action == 'partial_refund':
        refund_amount = round(value * 0.5, 2)
    
    # Enforce refund cap
    if suggested_action in ['full_refund', 'partial_refund'] and refund_amount > value:
        refund_amount = value
        
    reason = "High confidence match."
    is_auto = True
    
    # Rule 0: Angry Customer Escalation (New Feature!)
    if sentiment == 'negative':
        reason = "HIGH PRIORITY: Angry Customer Detected"
        is_auto = False
    # Rule 1: Cancelled orders cannot trigger redelivery
    elif status == 'cancelled' and suggested_action == 'redelivery':
        reason = "Redelivery blocked: Order is cancelled."
        suggested_action = "escalation"
        is_auto = False
    # Rule 2: Confidence Threshold
    elif avg_confidence < 0.75:
        reason = "Low confidence match."
        is_auto = False
    # Rule 4: Action Agreement
    elif not actions_agree:
        reason = "Precedent actions disagree."
        is_auto = False

    # Format the precedent data for the frontend (top-3 precedents)
    precedent_list = [
        {
            "id": p['ticket_id'], 
            "action": p['resolution_action'], 
            "similarity": round(float(similarities[i]), 2)
        } for i, p in zip(top_3_indices, precedents.to_dict('records'))
    ]
    
    # Top-3 Precedents Citation
    prec_citations = ", ".join([p['id'] for p in precedent_list])
    
    # Draft reply based on actions
    if is_auto:
        if suggested_action == 'full_refund':
            draft_reply = f"Apologies! A full refund of ₹{refund_amount} has been processed based on similar past issues ({prec_citations})."
        elif suggested_action == 'partial_refund':
            draft_reply = f"Apologies! A partial refund of ₹{refund_amount} has been processed based on similar past issues ({prec_citations})."
        elif suggested_action == 'redelivery':
            draft_reply = f"Apologies! A redelivery of your order has been scheduled based on similar past issues ({prec_citations})."
        elif suggested_action == 'coupon':
            draft_reply = f"Apologies! A discount coupon of ₹100 has been credited based on similar past issues ({prec_citations})."
        else:
            draft_reply = f"Apologies! Action {suggested_action} has been initiated based on past cases ({prec_citations})."
    else:
        draft_reply = f"We are reviewing your issue and will get back to you shortly. (Precedents considered: {prec_citations})"

    ticket_payload = {
        "ticket_id": row['ticket_id'],
        "order_id": row['order_id'],
        "issue": row['description'],
        "action": suggested_action,
        "confidence": round(avg_confidence, 2),
        "precedents": precedent_list,
        "status": status,
        "value": value,
        "refund_amount": refund_amount,
        "reason": reason,
        "is_auto": is_auto,
        "draft_reply": draft_reply,
        "resolved": False,
        "resolved_by": None,
        "resolved_action": None
    }
    
    return ticket_payload

def init_simulation():
    global ACTIVE_TICKETS, CURRENT_STREAM_INDEX
    
    # Reset log file
    try:
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] SYSTEM: Support resolution engine initialized.\n")
    except Exception as e:
        print(f"Error resetting log file: {e}")
        
    # Start with first 5 tickets
    ACTIVE_TICKETS = []
    for idx, row in incoming_data.head(5).iterrows():
        payload = process_ticket_by_row(idx, row)
        ACTIVE_TICKETS.append(payload)
        
        # Log initial auto-resolutions
        if payload['is_auto']:
            log_decision(f"AUTO-RESOLVED {payload['ticket_id']} ({payload['issue'][:25]}...) Action: {payload['action']} (Confidence: {int(payload['confidence']*100)}%)")
        else:
            log_decision(f"QUEUED {payload['ticket_id']} ({payload['issue'][:25]}...) for Human Review. Reason: {payload['reason']}")
            
    CURRENT_STREAM_INDEX = 5
    return {"status": "success", "message": "Simulation initialized with 5 active tickets"}

def simulate_next_ticket():
    global ACTIVE_TICKETS, CURRENT_STREAM_INDEX
    if CURRENT_STREAM_INDEX >= len(incoming_data):
        return {"status": "ended", "message": "No more new tickets to simulate"}
    
    row = incoming_data.iloc[CURRENT_STREAM_INDEX]
    payload = process_ticket_by_row(CURRENT_STREAM_INDEX, row)
    ACTIVE_TICKETS.append(payload)
    CURRENT_STREAM_INDEX += 1
    
    if payload['is_auto']:
        log_decision(f"AUTO-RESOLVED {payload['ticket_id']} ({payload['issue'][:25]}...) Action: {payload['action']} (Confidence: {int(payload['confidence']*100)}%)")
    else:
        log_decision(f"QUEUED {payload['ticket_id']} ({payload['issue'][:25]}...) for Human Review. Reason: {payload['reason']}")
        
    return payload

def resolve_ticket_action(ticket_id, action, operator="Human"):
    global ACTIVE_TICKETS
    for ticket in ACTIVE_TICKETS:
        if ticket['ticket_id'] == ticket_id:
            ticket['resolved'] = True
            ticket['resolved_by'] = operator
            ticket['resolved_action'] = action
            
            # Log detail
            log_decision(f"RESOLVED {ticket_id} by {operator}. Chosen Action: {action}. (Original Suggested: {ticket['action']})")
            return {"status": "success", "ticket": ticket}
            
    return {"status": "error", "message": "Ticket not found"}

def get_active_tickets():
    # Only return unresolved tickets
    return [t for t in ACTIVE_TICKETS if not t['resolved']]

def get_logs():
    if not os.path.exists(LOG_FILE):
        return []
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        return [line.strip() for line in lines[-30:]] # Return top 30 logs
    except Exception as e:
        return [f"Error reading logs: {e}"]

# Initialize at startup
init_simulation()