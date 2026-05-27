from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import database

app = FastAPI()

database.init_db()

app.mount("/static", StaticFiles(directory="static"), name="static")

class CreateTicket(BaseModel):
    customer_name: str
    customer_email: str
    subject: str
    description: str

class UpdateTicket(BaseModel):
    status: Optional[str] = None
    note: Optional[str] = None

def generate_ticket_id():
    conn = database.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM tickets")
    count = cursor.fetchone()["count"]
    conn.close()
    return f"TKT-{str(count + 1).zfill(3)}"

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.get("/create")
def create_page():
    return FileResponse("static/create.html")

@app.get("/ticket/{ticket_id}")
def ticket_page(ticket_id: str):
    return FileResponse("static/ticket.html")

@app.post("/api/tickets")
def create_ticket(ticket: CreateTicket):
    ticket_id = generate_ticket_id()
    conn = database.get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO tickets (ticket_id, customer_name, customer_email, subject, description)
            VALUES (?, ?, ?, ?, ?)
        """, (ticket_id, ticket.customer_name, ticket.customer_email,
              ticket.subject, ticket.description))
        conn.commit()
        cursor.execute("SELECT created_at FROM tickets WHERE ticket_id = ?", (ticket_id,))
        row = cursor.fetchone()
        return {"ticket_id": ticket_id, "created_at": row["created_at"]}
    finally:
        conn.close()

@app.get("/api/tickets")
def list_tickets(status: Optional[str] = None, search: Optional[str] = None):
    conn = database.get_connection()
    cursor = conn.cursor()
    query = "SELECT ticket_id, customer_name, subject, status, created_at FROM tickets WHERE 1=1"
    params = []

    if status:
        query += " AND status = ?"
        params.append(status)

    if search:
        query += """ AND (customer_name LIKE ? OR customer_email LIKE ?
                    OR ticket_id LIKE ? OR description LIKE ?)"""
        params.extend([f"%{search}%"] * 4)

    query += " ORDER BY created_at DESC"
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/api/tickets/{ticket_id}")
def get_ticket(ticket_id: str):
    conn = database.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,))
    ticket = cursor.fetchone()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    cursor.execute("""SELECT note_text, created_at FROM notes
                   WHERE ticket_id = ? ORDER BY created_at DESC""", (ticket_id,))
    notes = cursor.fetchall()
    conn.close()
    result = dict(ticket)
    result["notes"] = [dict(note) for note in notes]
    return result

@app.put("/api/tickets/{ticket_id}")
def update_ticket(ticket_id: str, update: UpdateTicket):
    conn = database.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,))
    ticket = cursor.fetchone()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if update.status:
        cursor.execute("""UPDATE tickets SET status = ?, updated_at = ?
                       WHERE ticket_id = ?""",
                       (update.status, datetime.now().isoformat(), ticket_id))
    if update.note:
        cursor.execute("INSERT INTO notes (ticket_id, note_text) VALUES (?, ?)",
                       (ticket_id, update.note))
    conn.commit()
    conn.close()
    return {"success": True, "updated_at": datetime.now().isoformat()}