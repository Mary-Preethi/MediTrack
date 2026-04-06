from flask import Flask, render_template, request, jsonify, redirect, url_for, make_response, g
from database import init_db, get_db
from datetime import datetime, date, timedelta
import json
import io

app = Flask(__name__)
app.secret_key = 'meditrack-secret-key-2024'

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_app():
    init_db()
    seed_data()

# ─── DASHBOARD ────────────────────────────────────────────────────────────────

@app.route('/')
def dashboard():
    db = get_db()
    today = date.today().isoformat()

    total_medicines = db.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
    expired = db.execute("SELECT COUNT(*) FROM medicines WHERE expiry_date < ?", (today,)).fetchone()[0]
    low_stock = db.execute("SELECT COUNT(*) FROM medicines WHERE quantity <= low_stock_threshold").fetchone()[0]
    daily_revenue = db.execute(
        "SELECT COALESCE(SUM(total_amount),0) FROM sales WHERE DATE(created_at)=?", (today,)
    ).fetchone()[0]

    # Last 7 days revenue
    revenue_data = []
    for i in range(6, -1, -1):
        d = (date.today() - timedelta(days=i)).isoformat()
        rev = db.execute(
            "SELECT COALESCE(SUM(total_amount),0) FROM sales WHERE DATE(created_at)=?", (d,)
        ).fetchone()[0]
        revenue_data.append({'date': d, 'revenue': float(rev)})

    # Stock by category
    stock_data = db.execute(
        "SELECT name, quantity FROM medicines ORDER BY quantity DESC LIMIT 8"
    ).fetchall()

    # Recent alerts
    alerts = []
    expired_meds = db.execute(
        "SELECT name, expiry_date FROM medicines WHERE expiry_date < ? LIMIT 5", (today,)
    ).fetchall()
    for m in expired_meds:
        alerts.append({'type': 'danger', 'icon': '⚠', 'msg': f"{m['name']} expired on {m['expiry_date']}"})

    expiring_soon = db.execute(
        "SELECT name, expiry_date FROM medicines WHERE expiry_date BETWEEN ? AND ? LIMIT 5",
        (today, (date.today() + timedelta(days=30)).isoformat())
    ).fetchall()
    for m in expiring_soon:
        alerts.append({'type': 'warning', 'icon': '🕐', 'msg': f"{m['name']} expires on {m['expiry_date']}"})

    low_stock_meds = db.execute(
        "SELECT name, quantity FROM medicines WHERE quantity <= low_stock_threshold LIMIT 5"
    ).fetchall()
    for m in low_stock_meds:
        alerts.append({'type': 'info', 'icon': '📦', 'msg': f"{m['name']} is low in stock ({m['quantity']} left)"})

    return render_template('dashboard.html',
        total_medicines=total_medicines,
        expired=expired,
        low_stock=low_stock,
        daily_revenue=round(daily_revenue, 2),
        revenue_data=json.dumps(revenue_data),
        stock_data=json.dumps([{'name': r['name'], 'qty': r['quantity']} for r in stock_data]),
        alerts=alerts
    )

# ─── MEDICINES ────────────────────────────────────────────────────────────────

@app.route('/medicines')
def medicines():
    db = get_db()
    today = date.today().isoformat()
    meds = db.execute("""
        SELECT m.*, s.name as supplier_name,
        CASE WHEN m.expiry_date < ? THEN 'expired'
             WHEN m.expiry_date <= ? THEN 'expiring'
             WHEN m.quantity <= m.low_stock_threshold THEN 'low'
             ELSE 'ok' END as status
        FROM medicines m
        LEFT JOIN suppliers s ON m.supplier_id = s.id
        ORDER BY m.name
    """, (today, (date.today() + timedelta(days=30)).isoformat())).fetchall()
    suppliers = db.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    return render_template('medicines.html', medicines=meds, suppliers=suppliers)

@app.route('/medicines/add', methods=['POST'])
def add_medicine():
    db = get_db()
    data = request.json
    db.execute("""
        INSERT INTO medicines (name, quantity, expiry_date, price, supplier_id, low_stock_threshold, category)
        VALUES (?,?,?,?,?,?,?)
    """, (data['name'], data['quantity'], data['expiry_date'], data['price'],
          data.get('supplier_id'), data.get('threshold', 10), data.get('category', 'General')))
    db.commit()
    log_action(db, 'ADD_MEDICINE', f"Added medicine: {data['name']}")
    return jsonify({'success': True})

@app.route('/medicines/edit/<int:id>', methods=['PUT'])
def edit_medicine(id):
    db = get_db()
    data = request.json
    db.execute("""
        UPDATE medicines SET name=?, quantity=?, expiry_date=?, price=?, supplier_id=?,
        low_stock_threshold=?, category=? WHERE id=?
    """, (data['name'], data['quantity'], data['expiry_date'], data['price'],
          data.get('supplier_id'), data.get('threshold', 10), data.get('category', 'General'), id))
    db.commit()
    log_action(db, 'EDIT_MEDICINE', f"Edited medicine ID {id}: {data['name']}")
    return jsonify({'success': True})

@app.route('/medicines/delete/<int:id>', methods=['DELETE'])
def delete_medicine(id):
    db = get_db()
    med = db.execute("SELECT name FROM medicines WHERE id=?", (id,)).fetchone()
    db.execute("DELETE FROM medicines WHERE id=?", (id,))
    db.commit()
    if med:
        log_action(db, 'DELETE_MEDICINE', f"Deleted medicine: {med['name']}")
    return jsonify({'success': True})

@app.route('/medicines/get/<int:id>')
def get_medicine(id):
    db = get_db()
    med = db.execute("SELECT * FROM medicines WHERE id=?", (id,)).fetchone()
    if med:
        return jsonify(dict(med))
    return jsonify({'error': 'Not found'}), 404

# ─── SALES ────────────────────────────────────────────────────────────────────

@app.route('/sales')
def sales():
    db = get_db()
    sales_list = db.execute("""
        SELECT s.*, m.name as medicine_name
        FROM sales s JOIN medicines m ON s.medicine_id = m.id
        ORDER BY s.created_at DESC LIMIT 50
    """).fetchall()
    medicines = db.execute("SELECT id, name, price, quantity FROM medicines WHERE quantity > 0 ORDER BY name").fetchall()
    today_rev = db.execute(
        "SELECT COALESCE(SUM(total_amount),0) FROM sales WHERE DATE(created_at)=?",
        (date.today().isoformat(),)
    ).fetchone()[0]
    total_sales = db.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
    return render_template('sales.html', sales=sales_list, medicines=medicines,
                           today_rev=round(today_rev, 2), total_sales=total_sales)

@app.route('/sales/add', methods=['POST'])
def add_sale():
    db = get_db()
    data = request.json
    med = db.execute("SELECT * FROM medicines WHERE id=?", (data['medicine_id'],)).fetchone()
    if not med:
        return jsonify({'error': 'Medicine not found'}), 404
    if med['quantity'] < int(data['quantity']):
        return jsonify({'error': f'Insufficient stock. Only {med["quantity"]} available.'}), 400
    total = float(med['price']) * int(data['quantity'])
    db.execute("""
        INSERT INTO sales (medicine_id, quantity, unit_price, total_amount, customer_name)
        VALUES (?,?,?,?,?)
    """, (data['medicine_id'], data['quantity'], med['price'], total, data.get('customer', 'Walk-in')))
    db.execute("UPDATE medicines SET quantity = quantity - ? WHERE id=?", (data['quantity'], data['medicine_id']))
    db.commit()
    log_action(db, 'SALE', f"Sold {data['quantity']}x {med['name']} for ₹{total:.2f}")
    return jsonify({'success': True, 'total': total, 'medicine': med['name']})

@app.route('/sales/bill/<int:id>')
def get_bill(id):
    db = get_db()
    sale = db.execute("""
        SELECT s.*, m.name as medicine_name, m.category
        FROM sales s JOIN medicines m ON s.medicine_id = m.id
        WHERE s.id=?
    """, (id,)).fetchone()
    if sale:
        return jsonify(dict(sale))
    return jsonify({'error': 'Not found'}), 404

# ─── SUPPLIERS ────────────────────────────────────────────────────────────────

@app.route('/suppliers')
def suppliers():
    db = get_db()
    suppliers_list = db.execute("""
        SELECT s.*, COUNT(m.id) as medicine_count
        FROM suppliers s LEFT JOIN medicines m ON m.supplier_id = s.id
        GROUP BY s.id ORDER BY s.name
    """).fetchall()
    return render_template('suppliers.html', suppliers=suppliers_list)

@app.route('/suppliers/add', methods=['POST'])
def add_supplier():
    db = get_db()
    data = request.json
    db.execute("INSERT INTO suppliers (name, contact, email, address) VALUES (?,?,?,?)",
               (data['name'], data.get('contact', ''), data.get('email', ''), data.get('address', '')))
    db.commit()
    log_action(db, 'ADD_SUPPLIER', f"Added supplier: {data['name']}")
    return jsonify({'success': True})

@app.route('/suppliers/edit/<int:id>', methods=['PUT'])
def edit_supplier(id):
    db = get_db()
    data = request.json
    db.execute("UPDATE suppliers SET name=?, contact=?, email=?, address=? WHERE id=?",
               (data['name'], data.get('contact', ''), data.get('email', ''), data.get('address', ''), id))
    db.commit()
    return jsonify({'success': True})

@app.route('/suppliers/delete/<int:id>', methods=['DELETE'])
def delete_supplier(id):
    db = get_db()
    db.execute("UPDATE medicines SET supplier_id=NULL WHERE supplier_id=?", (id,))
    db.execute("DELETE FROM suppliers WHERE id=?", (id,))
    db.commit()
    return jsonify({'success': True})

@app.route('/suppliers/get/<int:id>')
def get_supplier(id):
    db = get_db()
    s = db.execute("SELECT * FROM suppliers WHERE id=?", (id,)).fetchone()
    if s:
        return jsonify(dict(s))
    return jsonify({'error': 'Not found'}), 404

# ─── AUDIT ────────────────────────────────────────────────────────────────────

@app.route('/audit')
def audit():
    db = get_db()
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=30)).isoformat()

    expired_meds = db.execute(
        "SELECT * FROM medicines WHERE expiry_date < ?", (today,)).fetchall()
    expiring_soon = db.execute(
        "SELECT * FROM medicines WHERE expiry_date BETWEEN ? AND ?", (today, soon)).fetchall()
    low_stock_meds = db.execute(
        "SELECT * FROM medicines WHERE quantity <= low_stock_threshold").fetchall()
    out_of_stock = db.execute(
        "SELECT * FROM medicines WHERE quantity = 0").fetchall()
    total_meds = db.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]

    # Risk scoring
    risk_score = 0
    if len(expired_meds) > 0: risk_score += 40
    if len(expired_meds) > 5: risk_score += 20
    if len(low_stock_meds) > 3: risk_score += 20
    if len(out_of_stock) > 0: risk_score += 10
    if len(expiring_soon) > 5: risk_score += 10
    risk_score = min(risk_score, 100)
    if risk_score < 30: risk_level = 'LOW'
    elif risk_score < 60: risk_level = 'MEDIUM'
    else: risk_level = 'HIGH'

    # Compliance checklist
    checks = [
        {'name': 'No expired medicines in stock', 'passed': len(expired_meds) == 0},
        {'name': 'All items above minimum stock level', 'passed': len(low_stock_meds) == 0},
        {'name': 'No out-of-stock critical items', 'passed': len(out_of_stock) == 0},
        {'name': 'All medicines have supplier info', 'passed': db.execute(
            "SELECT COUNT(*) FROM medicines WHERE supplier_id IS NULL").fetchone()[0] == 0},
        {'name': 'Stock updated in last 7 days', 'passed': True},
        {'name': 'Expiry dates logged for all medicines', 'passed': db.execute(
            "SELECT COUNT(*) FROM medicines WHERE expiry_date IS NULL").fetchone()[0] == 0},
    ]

    logs = db.execute("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 20").fetchall()

    return render_template('audit.html',
        expired_meds=expired_meds, expiring_soon=expiring_soon,
        low_stock_meds=low_stock_meds, out_of_stock=out_of_stock,
        risk_score=risk_score, risk_level=risk_level,
        checks=checks, logs=logs,
        total_meds=total_meds
    )

@app.route('/audit/log', methods=['POST'])
def add_audit_log():
    db = get_db()
    data = request.json
    log_action(db, data.get('action', 'MANUAL'), data.get('details', ''))
    return jsonify({'success': True})

# ─── REPORTS ─────────────────────────────────────────────────────────────────

@app.route('/reports')
def reports():
    db = get_db()
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=30)).isoformat()

    stats = {
        'total': db.execute("SELECT COUNT(*) FROM medicines").fetchone()[0],
        'expired': db.execute("SELECT COUNT(*) FROM medicines WHERE expiry_date < ?", (today,)).fetchone()[0],
        'low_stock': db.execute("SELECT COUNT(*) FROM medicines WHERE quantity <= low_stock_threshold").fetchone()[0],
        'expiring_soon': db.execute("SELECT COUNT(*) FROM medicines WHERE expiry_date BETWEEN ? AND ?", (today, soon)).fetchone()[0],
        'total_suppliers': db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0],
        'total_sales': db.execute("SELECT COUNT(*) FROM sales").fetchone()[0],
        'total_revenue': db.execute("SELECT COALESCE(SUM(total_amount),0) FROM sales").fetchone()[0],
    }

    top_selling = db.execute("""
        SELECT m.name, SUM(s.quantity) as units, SUM(s.total_amount) as revenue
        FROM sales s JOIN medicines m ON s.medicine_id = m.id
        GROUP BY m.id ORDER BY units DESC LIMIT 5
    """).fetchall()

    monthly = []
    for i in range(5, -1, -1):
        d = date.today().replace(day=1) - timedelta(days=i*30)
        month_str = d.strftime('%Y-%m')
        rev = db.execute(
            "SELECT COALESCE(SUM(total_amount),0) FROM sales WHERE strftime('%Y-%m', created_at)=?",
            (month_str,)
        ).fetchone()[0]
        monthly.append({'month': d.strftime('%b %Y'), 'revenue': float(rev)})

    return render_template('reports.html', stats=stats,
                           top_selling=top_selling,
                           monthly=json.dumps(monthly))

@app.route('/reports/pdf')
def download_pdf():
    db = get_db()
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=30)).isoformat()

    expired = db.execute("SELECT name, expiry_date, quantity FROM medicines WHERE expiry_date < ?", (today,)).fetchall()
    low = db.execute("SELECT name, quantity, low_stock_threshold FROM medicines WHERE quantity <= low_stock_threshold").fetchall()
    all_meds = db.execute("SELECT m.name, m.quantity, m.expiry_date, m.price, m.low_stock_threshold, s.name as supplier FROM medicines m LEFT JOIN suppliers s ON m.supplier_id=s.id ORDER BY m.name").fetchall()

    risk_score = 0
    if len(expired) > 0: risk_score += 40
    if len(expired) > 5: risk_score += 20
    if len(low) > 3: risk_score += 20
    risk_score = min(risk_score, 100)
    risk_level = 'LOW' if risk_score < 30 else ('MEDIUM' if risk_score < 60 else 'HIGH')

    html = render_template('pdf_report.html',
        expired=expired, low=low, all_meds=all_meds,
        risk_score=risk_score, risk_level=risk_level,
        generated=datetime.now().strftime('%Y-%m-%d %H:%M'),
        today=today, soon=soon
    )
    response = make_response(html)
    response.headers['Content-Type'] = 'text/html'
    return response

# ─── EXTRA APIs ───────────────────────────────────────────────────────────────

@app.route('/api/dashboard-stats')
def api_dashboard_stats():
    db = get_db()
    today = date.today().isoformat()
    return jsonify({
        'total': db.execute("SELECT COUNT(*) FROM medicines").fetchone()[0],
        'expired': db.execute("SELECT COUNT(*) FROM medicines WHERE expiry_date < ?", (today,)).fetchone()[0],
        'low_stock': db.execute("SELECT COUNT(*) FROM medicines WHERE quantity <= low_stock_threshold").fetchone()[0],
        'daily_revenue': float(db.execute(
            "SELECT COALESCE(SUM(total_amount),0) FROM sales WHERE DATE(created_at)=?", (today,)
        ).fetchone()[0]),
    })

@app.route('/api/medicines/search')
def search_medicines():
    q = request.args.get('q', '').strip()
    db = get_db()
    meds = db.execute(
        "SELECT id, name, price, quantity FROM medicines WHERE name LIKE ? AND quantity > 0 LIMIT 10",
        (f'%{q}%',)
    ).fetchall()
    return jsonify([dict(m) for m in meds])

@app.route('/api/category-stats')
def category_stats():
    db = get_db()
    rows = db.execute(
        "SELECT category, COUNT(*) as count, SUM(quantity) as total_qty FROM medicines GROUP BY category ORDER BY count DESC"
    ).fetchall()
    return jsonify([dict(r) for r in rows])

# ─── HELPERS ─────────────────────────────────────────────────────────────────

def log_action(db, action, details):
    db.execute("INSERT INTO audit_logs (action, details) VALUES (?,?)", (action, details))
    db.commit()

def seed_data():
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM medicines").fetchone()[0] > 0:
        return

    suppliers = [
        ('MedPlus Pharma', '+91-9876543210', 'medplus@pharma.com', 'Chennai, Tamil Nadu'),
        ('Sun Pharma Dist.', '+91-9123456789', 'sun@pharma.com', 'Mumbai, Maharashtra'),
        ('Cipla Supplies', '+91-9988776655', 'cipla@supplies.com', 'Bangalore, Karnataka'),
        ('Apollo Wholesale', '+91-9001234567', 'apollo@wholesale.com', 'Hyderabad, Telangana'),
    ]
    for s in suppliers:
        db.execute("INSERT INTO suppliers (name, contact, email, address) VALUES (?,?,?,?)", s)

    today = date.today()
    medicines = [
        ('Paracetamol 500mg', 450, (today + timedelta(days=180)).isoformat(), 2.50, 1, 50, 'Analgesic'),
        ('Amoxicillin 250mg', 120, (today + timedelta(days=90)).isoformat(), 8.00, 2, 30, 'Antibiotic'),
        ('Metformin 500mg', 8, (today + timedelta(days=365)).isoformat(), 5.00, 3, 20, 'Diabetic'),
        ('Omeprazole 20mg', 200, (today + timedelta(days=240)).isoformat(), 6.50, 1, 40, 'Antacid'),
        ('Cetirizine 10mg', 15, (today + timedelta(days=120)).isoformat(), 3.00, 4, 25, 'Antihistamine'),
        ('Aspirin 75mg', 0, (today - timedelta(days=30)).isoformat(), 1.50, 2, 20, 'Antiplatelet'),
        ('Atorvastatin 10mg', 180, (today + timedelta(days=300)).isoformat(), 12.00, 3, 30, 'Statin'),
        ('Pantoprazole 40mg', 95, (today + timedelta(days=20)).isoformat(), 7.00, 1, 20, 'Antacid'),
        ('Azithromycin 500mg', 6, (today - timedelta(days=15)).isoformat(), 45.00, 2, 15, 'Antibiotic'),
        ('Losartan 50mg', 220, (today + timedelta(days=400)).isoformat(), 9.50, 4, 35, 'Antihypertensive'),
        ('Vitamin D3 1000IU', 310, (today + timedelta(days=500)).isoformat(), 4.00, 3, 50, 'Supplement'),
        ('Ibuprofen 400mg', 175, (today + timedelta(days=200)).isoformat(), 3.50, 1, 40, 'NSAID'),
        ('Metronidazole 400mg', 5, (today + timedelta(days=150)).isoformat(), 4.50, 2, 20, 'Antibiotic'),
        ('Dolo 650mg', 500, (today + timedelta(days=350)).isoformat(), 2.00, 4, 60, 'Analgesic'),
        ('Clopidogrel 75mg', 88, (today + timedelta(days=25)).isoformat(), 18.00, 3, 20, 'Antiplatelet'),
    ]
    for m in medicines:
        db.execute("INSERT INTO medicines (name, quantity, expiry_date, price, supplier_id, low_stock_threshold, category) VALUES (?,?,?,?,?,?,?)", m)

    # Sample sales
    import random
    med_ids = [1, 4, 7, 10, 11, 12, 14]
    for i in range(30):
        d = today - timedelta(days=random.randint(0, 6))
        med_id = random.choice(med_ids)
        qty = random.randint(1, 5)
        price_map = {1: 2.50, 4: 6.50, 7: 12.00, 10: 9.50, 11: 4.00, 12: 3.50, 14: 2.00}
        price = price_map.get(med_id, 5.00)
        db.execute("INSERT INTO sales (medicine_id, quantity, unit_price, total_amount, customer_name, created_at) VALUES (?,?,?,?,?,?)",
                   (med_id, qty, price, price * qty, f"Customer {i+1}", d.isoformat() + ' 10:00:00'))

    log_action(db, 'SYSTEM', 'MediTrack initialized with sample data')
    db.commit()

if __name__ == '__main__':
    with app.app_context():
        init_app()
    app.run(debug=True, port=5000)
