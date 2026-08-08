import warnings
warnings.filterwarnings("ignore")
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import os
import datetime
import json
import re
import google.generativeai as genai
from dotenv import load_dotenv

def enforce_we_in_reply(text: str) -> str:
    if not text:
        return text

    def is_sentence_start(start_idx):
        prefix = text[:start_idx].rstrip()
        return not prefix or prefix[-1] in '.!?\n'

    phrases = [
        ("I'm", "We are", "we are"),
        ("i'm", "we are", "we are"),
        ("I've", "We have", "we have"),
        ("i've", "we have", "we have"),
        ("I'll", "We will", "we will"),
        ("i'll", "we will", "we will"),
        ("I'd", "We would", "we would"),
        ("i'd", "we would", "we would"),
        ("I am", "We are", "we are"),
        ("i am", "we are", "we are"),
        ("I have", "We have", "we have"),
        ("i have", "we have", "we have"),
        ("I will", "We will", "we will"),
        ("i will", "we will", "we will"),
        ("My", "Our", "our"),
        ("my", "our", "our"),
        ("Me", "Us", "us"),
        ("me", "us", "us"),
        ("Mine", "Ours", "ours"),
        ("mine", "ours", "ours"),
        ("Myself", "Ourselves", "ourselves"),
        ("myself", "ourselves", "ourselves"),
        ("I", "We", "we"),
        ("i", "we", "we")
    ]

    res = text
    for singular, repl_cap, repl_low in phrases:
        pattern = r'\b' + re.escape(singular) + r'\b'
        def make_repl(m):
            return repl_cap if is_sentence_start(m.start()) else repl_low
        res = re.sub(pattern, make_repl, res)

    return res

def generate_dynamic_fallback_reply(ticket_id: str, order_id: str, issue: str, action: str, refund_amount: float, status: str, value: float = 0, reason: str = "") -> str:
    issue_str = str(issue).strip()
    issue_lower = issue_str.lower()
    val_str = f" (Value: ₹{int(value)})" if value > 0 else ""
    is_cancelled = 'cancelled' in str(status).lower()
    
    if action == 'full_refund' and refund_amount > 0:
        return f"We apologize for the issue with order #{order_id} ('{issue_str}'). We have processed a full refund of ₹{int(refund_amount)} to your original payment method."
    elif action == 'partial_refund' and refund_amount > 0:
        return f"We are sorry for the issue regarding order #{order_id} ('{issue_str}'). We have credited a partial refund of ₹{int(refund_amount)} directly to your wallet."
    elif action == 'redelivery' and not is_cancelled:
        return f"We sincerely apologize for the inconvenience with order #{order_id} ('{issue_str}'). We have dispatched a replacement delivery for your order immediately."
    elif action == 'coupon':
        return f"We sincerely apologize for the delay with order #{order_id} ('{issue_str}'). We have added a ₹50 Zepto Apology Coupon (ZEPTO50) to your account."
    
    # Specific issue-driven replies
    if any(k in issue_lower for k in ['rotten', 'spoiled', 'bad', 'damaged', 'broken', 'spilled', 'expired', 'stale', 'worst', 'terrible', 'horrible']):
        if is_cancelled:
            return f"We deeply apologize for the quality issue regarding '{issue_str}' in order #{order_id}{val_str}. As the order is cancelled, we are prioritizing your refund verification."
        return f"We deeply apologize for the quality issue regarding '{issue_str}' in order #{order_id}{val_str}. Our quality team has been alerted and we are prioritizing your resolution."
    elif any(k in issue_lower for k in ['missing', 'not received', "didn't get", 'did not get', 'less', 'short', 'not in', 'bag']):
        if is_cancelled:
            return f"We apologize for the missing item ('{issue_str}') in order #{order_id}{val_str}. Our support team is cross-checking order details to process your refund."
        return f"We apologize for the missing item ('{issue_str}') in order #{order_id}{val_str}. We are cross-checking with our fulfillment hub and will update you shortly."
    elif any(k in issue_lower for k in ['wrong', 'different', 'instead', 'other', 'rice', 'brand', 'butter']):
        if is_cancelled:
            return f"We apologize for the item mismatch ('{issue_str}') in order #{order_id}{val_str}. Since this order was cancelled, we are expediting your refund processing."
        return f"We apologize for the item mismatch ('{issue_str}') in order #{order_id}{val_str}. We are arranging a prompt resolution with our support team."
    elif any(k in issue_lower for k in ['delay', 'late', 'past', 'time', 'waiting', 'slow', 'min']):
        return f"We apologize for the delivery delay for order #{order_id} ('{issue_str}'). Our logistics team is expediting your resolution immediately."
    elif any(k in issue_lower for k in ['money', 'refund', 'payment']):
        return f"We acknowledge your refund inquiry for order #{order_id} ('{issue_str}'). We are cross-referencing your transaction with our payment gateway."
    elif is_cancelled:
        return f"We understand your concern regarding cancelled order #{order_id} ('{issue_str}'). Our support team is verifying the payment status to process your refund."
    else:
        return f"We have logged your ticket for order #{order_id} ('{issue_str}'). Our support team is reviewing the details{val_str} and will assist you promptly."

load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

# 1. Load Data
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "../sample_data")
LOG_FILE = os.path.join(BASE_DIR, "decisions.log")

resolved_tickets = pd.read_csv(os.path.join(DATA_DIR, "RESOLV~1.CSV"))
new_tickets = pd.read_csv(os.path.join(DATA_DIR, "NEW_TI~1.CSV"))
orders_context = pd.read_csv(os.path.join(DATA_DIR, "ORDERS~1.CSV"))

# Merge to get order status and value
incoming_data = pd.merge(new_tickets, orders_context, on="order_id", how="left")

# 2. Setup TF-IDF Vectorizer with n-grams and sublinear term frequency
vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2), sublinear_tf=True)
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
    # Vectorize single new ticket using TF-IDF model
    new_ticket_vec = vectorizer.transform([str(row['description'])])
    similarities = cosine_similarity(new_ticket_vec, tfidf_matrix_history)[0]
    
    # Get top 3 precedents for this specific ticket
    top_3_indices = similarities.argsort()[-3:][::-1]
    precedents = resolved_tickets.iloc[top_3_indices]
    text_similarity = float(similarities[top_3_indices].mean())
    
    actions = precedents['resolution_action'].tolist()
    actions_agree = len(set(actions)) == 1
    most_common_action = max(set(actions), key=actions.count)
    agreement_count = actions.count(most_common_action)
    agreement_ratio = agreement_count / len(actions)
    
    suggested_action = actions[0] if actions_agree else "escalation"
    
    # CSAT Quality Weight (Avg historical rating / 5.0)
    avg_csat = float(precedents['csat'].mean()) if 'csat' in precedents.columns else 4.0
    if pd.isna(avg_csat):
        avg_csat = 4.0
    
    # Multi-factor TF-IDF Confidence Score
    avg_confidence = round(0.50 * text_similarity + 0.35 * agreement_ratio + 0.15 * (avg_csat / 5.0), 2)
    
    status = str(row.get('delivery_status', '')).lower()
    
    # Handle Pandas NaN properly when extracting value
    raw_value = row.get('value_inr', 0)
    value = float(raw_value) if pd.notna(raw_value) else 0.0
    
    # Sentiment Analysis (Angry Customer Detection)
    text_upper = str(row['description']).upper()
    angry_keywords = ['WORST', 'TERRIBLE', 'RUINED', 'STOLE', 'HORRIBLE', 'ANGRY', 'UNACCEPTABLE', 'REFUND NOW']
    has_angry_words = any(keyword in text_upper for keyword in angry_keywords)
    is_yelling = text_upper.count('!') >= 3
    sentiment = 'negative' if (has_angry_words or is_yelling) else 'neutral'
    
    # Calculate Refund Amount (Rule 3 validation check)
    refund_amount = 0.0
    if suggested_action == 'full_refund':
        refund_amount = value
    elif suggested_action == 'partial_refund':
        refund_amount = round(value * 0.5, 2)
    elif suggested_action == 'coupon':
        refund_amount = 50.0
    
    # Enforce refund cap
    if suggested_action in ['full_refund', 'partial_refund'] and refund_amount > value:
        refund_amount = value
        
    reason = "High confidence match."
    is_auto = True
    
    # PDF Validation Scenarios & Strict Rules:
    
    # Rule 0: Angry Customer Escalation
    if sentiment == 'negative':
        reason = "HIGH PRIORITY: Angry Customer Detected"
        is_auto = False
        
    # Rule 1: Cancelled orders ONLY block redeliveries
    elif status == 'cancelled' and suggested_action == 'redelivery':
        reason = "Redelivery blocked: Order is cancelled."
        suggested_action = "escalation"
        is_auto = False
        
    # Rule 2: Unanimous Precedent Agreement
    elif not actions_agree:
        reason = "Precedent actions disagree."
        suggested_action = "escalation"
        is_auto = False
        
    # Rule 3: High Confidence Threshold
    elif avg_confidence < 0.80:
        reason = "Low confidence match."
        is_auto = False

    # Format the precedent data for the frontend (top-3 precedents)
    precedent_list = [
        {
            "id": p['ticket_id'], 
            "action": p['resolution_action'], 
            "similarity": round(float(similarities[i]), 2)
        } for i, p in zip(top_3_indices, precedents.to_dict('records'))
    ]
    
    # Draft reply based on actions & Gemini API / dynamic fallback
    draft_reply = ""
    is_gemini = False
    
    # Try calling Gemini API with modern model names if API key is provided
    if GEMINI_API_KEY:
        prompt = f"""
        You represent Zepto Customer Support. Draft a very brief, empathetic 1-2 sentence reply to the customer for Order #{str(row['order_id'])} on behalf of Zepto.
        IMPORTANT REQUIREMENTS:
        - Always mention the Order ID ({str(row['order_id'])}) or specific item/issue ("{str(row['description'])}") in your reply.
        - Speak as the company using 'we', 'us', and 'our' (e.g., "We apologize for order {str(row['order_id'])}...", "We have issued..."). Do NOT use 'I', 'me', or 'my'.
        Customer issue: "{str(row['description'])}"
        Order ID: {str(row['order_id'])}
        Action taken by system: "{suggested_action}"
        Delivery Status: "{status}"
        Order Value: ₹{value}
        Calculated Refund Amount: ₹{refund_amount}
        Status: {'Auto-resolving' if is_auto else 'Escalating to human review'}
        Do not include placeholders, just write the final response text to send to the user.
        """
        for model_name in ['gemini-2.0-flash', 'gemini-2.5-flash', 'gemini-2.0-flash-lite']:
            try:
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(prompt)
                if response and response.text and response.text.strip():
                    draft_reply = enforce_we_in_reply(response.text.strip())
                    is_gemini = True
                    break
            except Exception:
                continue

    # If Gemini API is disabled, quota-limited, or failed, generate an order-specific dynamic reply
    if not is_gemini or not draft_reply:
        draft_reply = generate_dynamic_fallback_reply(
            ticket_id=str(row['ticket_id']),
            order_id=str(row['order_id']),
            issue=str(row['description']),
            action=suggested_action,
            refund_amount=refund_amount,
            status=status,
            value=value,
            reason=reason
        )

    # Final pass to strictly enforce 'we' / 'us' / 'our' instead of 'I' / 'me' / 'my'
    draft_reply = enforce_we_in_reply(draft_reply)

    ticket_payload = {
        "ticket_id": str(row['ticket_id']),
        "order_id": str(row['order_id']),
        "issue": str(row['description']),
        "value": value,
        "is_auto": is_auto,
        "action": suggested_action,
        "confidence": round(avg_confidence, 2),
        "reason": reason,
        "draft_reply": draft_reply,
        "is_gemini": is_gemini,
        "precedents": precedent_list,
        "status": status,
        "refund_amount": refund_amount,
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