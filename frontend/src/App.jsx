import React, { useEffect, useState } from 'react';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export default function App() {
  const [visibleData, setVisibleData] = useState({ auto_resolved: [], needs_human: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  
  const [selectedTicket, setSelectedTicket] = useState(null);

  // Fetch initial data
  useEffect(() => {
    fetch(`${API_BASE}/api/tickets`)
      .then((res) => res.json())
      .then((data) => {
        setVisibleData({
          auto_resolved: data?.auto_resolved || [],
          needs_human: data?.needs_human || []
        });
        setLoading(false);
      })
      .catch((err) => {
        console.error("Fetch error:", err);
        setError("Backend connection failed.");
        setLoading(false);
      });
  }, []);

  // Real-time stream simulation (Bonus feature!)
  useEffect(() => {
    if (loading || error) return;
    const interval = setInterval(() => {
      fetch(`${API_BASE}/api/stream`)
        .then(res => res.json())
        .then(newTicket => {
          if (newTicket.status === "ended") {
            clearInterval(interval);
            return;
          }
          
          setVisibleData((prevVisible) => {
            const isAuto = newTicket.is_auto;
            return {
              auto_resolved: isAuto ? [newTicket, ...prevVisible.auto_resolved] : prevVisible.auto_resolved,
              needs_human: !isAuto ? [newTicket, ...prevVisible.needs_human] : prevVisible.needs_human,
            };
          });
        })
        .catch(err => console.error("Stream fetch error:", err));
    }, 4000); // Fetch a new ticket every 4 seconds
    return () => clearInterval(interval);
  }, [loading, error]);

  const handleApprove = (ticket) => {
    // Log action to backend
    fetch(`${API_BASE}/api/log`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ticket_id: ticket.ticket_id,
        action_taken: ticket.action || "Approved",
        confidence: ticket.confidence
      })
    }).catch(e => console.error("Log error:", e));

    // Update UI state
    setVisibleData(prev => ({
      needs_human: prev.needs_human.filter(t => t.ticket_id !== ticket.ticket_id),
      auto_resolved: [
        { ...ticket, is_auto: true, resolved_action: ticket.action }, 
        ...prev.auto_resolved.filter(t => t.ticket_id !== ticket.ticket_id)
      ]
    }));
    setSelectedTicket(null);
  };

  if (loading) {
    return (
      <div className="center-screen">
        <h2>Loading Zepto Support...</h2>
      </div>
    );
  }

  if (error) {
    return (
      <div className="center-screen">
        <h2 style={{ color: 'red' }}>Connection Error</h2>
        <p>{error}</p>
      </div>
    );
  }

  const total = visibleData.auto_resolved.length + visibleData.needs_human.length;
  const autoRate = total === 0 ? 0 : Math.round((visibleData.auto_resolved.length / total) * 100);
  
  const allVisibleTickets = [...visibleData.auto_resolved, ...visibleData.needs_human];
  const avgConfidence = allVisibleTickets.length === 0 ? 0 : 
    Math.round((allVisibleTickets.reduce((acc, t) => acc + (t.confidence || 0), 0) / allVisibleTickets.length) * 100);

  return (
    <div className="app-wrapper">
      <header className="top-nav-bar">
        <div className="brand-left">
          <div className="logo-circle">⚡</div>
          <h1>Ticket Resolution Dashboard</h1>
        </div>
        
        <div className="nav-stats">
          <div className="stat-item">
            <span className="stat-title">Tickets</span>
            <span className="stat-value primary">{total}</span>
          </div>
          <div className="stat-item">
            <span className="stat-title">Auto-Res</span>
            <span className="stat-value success">{autoRate}%</span>
          </div>
          <div className="stat-item">
            <span className="stat-title">Confidence</span>
            <span className="stat-value warning">{avgConfidence}%</span>
          </div>
        </div>

        <div className="nav-right">
          <div className="profile-icon">👤</div>
        </div>
      </header>

      <main className="dashboard-main">
        {/* Needs Review Column */}
        <section className="lane-column">
          <div className="lane-header">
            <h2 className="lane-title">Needs Review <span className="badge danger">{visibleData.needs_human.length}</span></h2>
          </div>
          <div className="ticket-scroll-area">
            {visibleData.needs_human.length === 0 ? (
              <div style={{ color: '#8F9BB3' }}>No pending escalations.</div>
            ) : (
              visibleData.needs_human.map(ticket => (
                <div key={ticket.ticket_id} className="ticket-card review" onClick={() => setSelectedTicket(ticket)}>
                  <div className="card-indicator" />
                  
                  <div className="card-top-tags">
                    <span className="card-id-tags">#{ticket.ticket_id} • Ord: {ticket.order_id}</span>
                    <span className="conf-tag">⚡ {Math.round(ticket.confidence * 100)}% Conf.</span>
                  </div>
                  
                  <h3 className="card-title">{ticket.issue}</h3>
                  
                  {ticket.reason.includes("HIGH PRIORITY") ? (
                    <div style={{ background: '#FF3D71', color: 'white', padding: '0.25rem 0.5rem', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.75rem', display: 'inline-block' }}>
                      🚨 {ticket.reason}
                    </div>
                  ) : (
                    <div style={{ color: '#FF3D71', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.75rem' }}>
                      ↳ {ticket.reason}
                    </div>
                  )}

                  <div className="card-meta-box">
                    <span className="meta-pill">Value: ₹{ticket.value}</span>
                    <span className="meta-pill suggested">↺ {ticket.action || "Escalation"} Suggested</span>
                  </div>

                  <div className="quote-block">
                    " {ticket.draft_reply || "Customer requires assistance with this issue."} "
                  </div>

                  <div className="card-actions">
                    <button 
                      className="btn btn-primary" 
                      onClick={(e) => { e.stopPropagation(); handleApprove(ticket); }}
                    >
                      ✓ Approve {ticket.action === 'escalation' ? 'Review' : 'Action'}
                    </button>
                    <button 
                      className="btn btn-secondary"
                      onClick={(e) => { e.stopPropagation(); setSelectedTicket(ticket); }}
                    >
                      ✎ Override
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        {/* Auto-Resolved Column */}
        <section className="lane-column">
          <div className="lane-header">
            <h2 className="lane-title">Auto-Resolved <span className="badge success">{autoRate}%</span></h2>
          </div>
          <div className="ticket-scroll-area">
            {visibleData.auto_resolved.length === 0 ? (
              <div style={{ color: '#8F9BB3' }}>No automated resolutions yet.</div>
            ) : (
              visibleData.auto_resolved.map(ticket => (
                <div key={ticket.ticket_id} className="ticket-card auto" style={{ cursor: 'pointer' }} onClick={() => setSelectedTicket(ticket)}>
                  <div className="card-indicator" />
                  <div className="card-top-tags">
                    <span className="card-id-tags" style={{ color: '#00D68F', fontWeight: '700' }}>#{ticket.ticket_id}</span>
                    <span className="card-id-tags" style={{ color: '#00D68F' }}>✓ Resolved Just Now</span>
                  </div>
                  <h3 className="card-title" style={{ fontSize: '1.1rem', marginBottom: '0.5rem' }}>{ticket.issue}</h3>
                  <div className="card-meta-box" style={{ marginBottom: 0 }}>
                    <span className="meta-pill" style={{ background: '#E4F9F2', color: '#00D68F', border: 'none' }}>
                      Action: {ticket.resolved_action || ticket.action}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </main>

      {/* Slide-over Panel for Detail View */}
      {selectedTicket && (
        <div className="slide-over-overlay" onClick={() => setSelectedTicket(null)}>
          <div className="slide-over-panel" onClick={(e) => e.stopPropagation()}>
            <TicketDetailView 
              ticket={selectedTicket} 
              onClose={() => setSelectedTicket(null)} 
              onApprove={() => handleApprove(selectedTicket)}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function TicketDetailView({ ticket, onClose, onApprove }) {
  const isMissing = ticket.issue.toLowerCase().includes('missing');
  
  const [isEditing, setIsEditing] = useState(false);
  const [editedDraft, setEditedDraft] = useState(ticket.draft_reply);
  
  // Aggregate precedents by action for the Similar Resolutions cards
  const precedents = ticket.precedents || [];
  const actionCounts = {};
  const actionSims = {};
  
  precedents.forEach(p => {
    if (!actionCounts[p.action]) {
      actionCounts[p.action] = 0;
      actionSims[p.action] = 0;
    }
    actionCounts[p.action] += 1;
    actionSims[p.action] += p.similarity;
  });

  const aggregatedResolutions = Object.keys(actionCounts).map(action => {
    const count = actionCounts[action];
    const avgSim = actionSims[action] / count;
    const percentage = Math.round((count / precedents.length) * 100);
    return {
      action,
      percentage,
      avgSim
    };
  }).sort((a, b) => b.percentage - a.percentage);

  // Default selected action is either the one suggested, or the top aggregated one
  const defaultAction = ticket.action !== 'escalation' ? ticket.action : 
    (aggregatedResolutions.length > 0 ? aggregatedResolutions[0].action : 'escalation');
  
  const [selectedAction, setSelectedAction] = useState(defaultAction);

  const generateReplyForAction = (action) => {
    const issue = ticket.issue || 'item';
    const order_id = ticket.order_id || '';
    const value = ticket.value || 0;
    
    if (action === 'redelivery') {
      return `We apologize for the issue with order ${order_id} ('${issue}'). We have dispatched a replacement delivery for your order immediately.`;
    } else if (action === 'full_refund') {
      return `We apologize for the issue with order ${order_id} ('${issue}'). We have processed a full refund of ₹${Math.round(value)} to your original payment method.`;
    } else if (action === 'partial_refund') {
      return `We are sorry for the issue regarding order ${order_id} ('${issue}'). We have credited a partial refund of ₹${Math.round(value * 0.5)} directly to your wallet.`;
    } else if (action === 'coupon') {
      return `We sincerely apologize for the delay with order ${order_id} ('${issue}'). We have added a ₹50 Zepto Apology Coupon (ZEPTO50) directly to your account.`;
    } else {
      return `We understand your concern regarding order ${order_id} ('${issue}'). Our support team is reviewing the details and will assist you promptly.`;
    }
  };

  const handleSelectAction = (action) => {
    setSelectedAction(action);
    setEditedDraft(generateReplyForAction(action));
  };
  
  const handleSend = () => {
    // Pass the overridden data back up to the approve handler
    onApprove({
      ...ticket,
      action: selectedAction,
      draft_reply: editedDraft
    });
  };
  
  return (
    <>
      <header className="detail-header">
        <div className="detail-title">
          <div className="logo-circle" style={{ width: '2rem', height: '2rem', fontSize: '1rem' }}>⚡</div>
          Ticket Detail
        </div>
        <button className="close-btn" onClick={onClose}>✕</button>
      </header>

      <main className="detail-content">
        <div className="detail-tags">
          <span className="tag-red">{isMissing ? 'MISSING ITEM' : 'ESCALATION'}</span>
          <span className="tag-gray">#{ticket.ticket_id}</span>
        </div>
        
        <h2 className="detail-issue-title">{ticket.issue}</h2>

        <div className="order-box">
          <div className="order-box-header">
            <div>
              <div className="order-id-label">Order #{ticket.order_id}</div>
              <div className="order-time">Delivered at 12:04 PM</div>
            </div>
            <span style={{ color: '#4F35E1', fontSize: '1.25rem' }}>↗</span>
          </div>

          <div className="item-list">
            <div className="order-item">
              <span className={`item-qty ${isMissing ? '' : 'ok'}`}>1x</span>
              <span className="item-name" style={{ fontWeight: '700' }}>{ticket.issue || 'Flagged Item'}</span>
              <span className={`item-status ${isMissing ? 'missing' : 'ok'}`}>{isMissing ? 'Missing' : 'Flagged'}</span>
            </div>
          </div>
        </div>

        <div className="section-label">↺ Similar Resolutions</div>
        
        {aggregatedResolutions.length > 0 ? aggregatedResolutions.map((res, idx) => {
          const isSelected = selectedAction === res.action;
          return (
            <div 
              key={idx} 
              className={`resolution-card ${isSelected ? 'selected' : ''}`}
              style={{ cursor: 'pointer' }}
              onClick={() => handleSelectAction(res.action)}
            >
              <div className="res-header">
                <span className="res-title">{res.action.replace('_', ' ').toUpperCase()}</span>
                <span className="res-rating">⭐ {Math.round(res.avgSim * 50) / 10}</span>
              </div>
              <div className="res-desc">
                Used in {res.percentage}% of similar cases.
              </div>
            </div>
          );
        }) : (
          <div style={{ color: '#8F9BB3', fontSize: '0.875rem', marginBottom: '1rem' }}>No precedent data available.</div>
        )}

        <div className="section-label" style={{ marginTop: '2rem' }}>
          Suggested Reply <span className="ai-badge">AI Drafted</span>
        </div>
        
        {isEditing ? (
          <textarea 
            className="draft-box" 
            style={{ width: '100%', minHeight: '120px', resize: 'vertical', fontFamily: 'inherit' }}
            value={editedDraft}
            onChange={(e) => setEditedDraft(e.target.value)}
          />
        ) : (
          <div className="draft-box">
            {editedDraft}
          </div>
        )}
      </main>

      <footer className="detail-bottom-bar">
        <button 
          className="btn-edit" 
          onClick={() => setIsEditing(!isEditing)}
          style={{ background: isEditing ? '#FFE5EE' : '', color: isEditing ? '#FF3D71' : '' }}
        >
          {isEditing ? '✕ Cancel' : '✎ Edit'}
        </button>
        <button className="btn-send" onClick={handleSend}>
          ➤ Approve {selectedAction.replace('_', ' ').toUpperCase()} & Send
        </button>
      </footer>
    </>
  );
}