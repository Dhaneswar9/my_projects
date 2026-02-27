from flask import Flask, render_template, request, jsonify, redirect, url_for
from models import get_db, init_db, seed_slots
from detection import detector
from sms import send_sms, notify_wrong_slot, notify_wrong_parking, notify_payment
from generate_qr import generate_qr_codes
from datetime import datetime
import math
import os

app = Flask(__name__)


# ===================== PAGE ROUTES =====================

@app.route('/')
def index():
    return redirect(url_for('admin'))


@app.route('/entry')
def entry():
    """Entry gate - opened by scanning entry QR code."""
    return render_template('register.html')


@app.route('/exit')
def exit_gate():
    """Exit gate - opened by scanning exit QR code."""
    return render_template('exit.html')


@app.route('/admin')
def admin():
    """Admin dashboard."""
    return render_template('admin.html')


# ===================== API ROUTES =====================

@app.route('/api/slots', methods=['GET'])
def get_slots():
    """Get parking slots, optionally filtered by vehicle type."""
    vehicle_type = request.args.get('type', None)
    conn = get_db()

    if vehicle_type:
        slots = conn.execute(
            "SELECT * FROM slots WHERE slot_type = ? AND is_available = 1",
            (vehicle_type,)
        ).fetchall()
    else:
        slots = conn.execute("SELECT * FROM slots").fetchall()

    conn.close()
    return jsonify([dict(s) for s in slots])


@app.route('/api/register', methods=['POST'])
def register_vehicle():
    """Register a vehicle at the entry gate."""
    data = request.get_json()
    vehicle_no = data.get('vehicle_no', '').strip().upper()
    phone_no = data.get('phone_no', '').strip()
    slot_id = data.get('slot_id')
    vehicle_type = data.get('vehicle_type')

    if not all([vehicle_no, phone_no, slot_id, vehicle_type]):
        return jsonify({'error': 'All fields are required'}), 400

    conn = get_db()

    # Check if vehicle already registered
    existing = conn.execute(
        "SELECT * FROM registrations WHERE vehicle_no = ? AND is_active = 1",
        (vehicle_no,)
    ).fetchone()
    if existing:
        conn.close()
        return jsonify({'error': 'Vehicle is already registered in the parking'}), 400

    # Check slot availability
    slot = conn.execute(
        "SELECT * FROM slots WHERE id = ? AND is_available = 1", (slot_id,)
    ).fetchone()
    if not slot:
        conn.close()
        return jsonify({'error': 'Selected slot is not available'}), 400

    # Create registration
    conn.execute(
        "INSERT INTO registrations (vehicle_no, phone_no, slot_id, vehicle_type) VALUES (?, ?, ?, ?)",
        (vehicle_no, phone_no, slot_id, vehicle_type)
    )

    # Mark slot as occupied
    conn.execute("UPDATE slots SET is_available = 0 WHERE id = ?", (slot_id,))
    conn.commit()

    slot_info = dict(slot)
    conn.close()

    send_sms(
        phone_no,
        f"Welcome! Vehicle {vehicle_no} registered at slot {slot_info['slot_number']}. "
        f"Rate: Rs.{slot_info['price_per_hour']}/hr. Happy parking!"
    )

    return jsonify({
        'message': 'Registration successful',
        'slot_number': slot_info['slot_number'],
        'vehicle_no': vehicle_no,
        'price_per_hour': slot_info['price_per_hour']
    })


@app.route('/api/checkout', methods=['POST'])
def checkout():
    """Look up vehicle bill at the exit gate."""
    data = request.get_json()
    vehicle_no = data.get('vehicle_no', '').strip().upper()

    if not vehicle_no:
        return jsonify({'error': 'Vehicle number is required'}), 400

    conn = get_db()

    reg = conn.execute("""
        SELECT r.*, s.slot_number, s.price_per_hour
        FROM registrations r
        JOIN slots s ON r.slot_id = s.id
        WHERE r.vehicle_no = ? AND r.is_active = 1
    """, (vehicle_no,)).fetchone()

    if not reg:
        conn.close()
        return jsonify({'error': 'No active registration found for this vehicle'}), 404

    reg = dict(reg)

    # Calculate duration and fee
    entry_time = datetime.strptime(reg['entry_time'], "%Y-%m-%d %H:%M:%S")
    now = datetime.now()
    duration_hours = max((now - entry_time).total_seconds() / 3600, 0.5)
    parking_fee = math.ceil(duration_hours) * reg['price_per_hour']

    # Get fines
    fines_total = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) as total FROM fines WHERE registration_id = ?",
        (reg['id'],)
    ).fetchone()['total']

    fine_details = conn.execute(
        "SELECT * FROM fines WHERE registration_id = ?",
        (reg['id'],)
    ).fetchall()

    total = parking_fee + fines_total
    conn.close()

    return jsonify({
        'registration_id': reg['id'],
        'vehicle_no': reg['vehicle_no'],
        'phone_no': reg['phone_no'],
        'slot_number': reg['slot_number'],
        'vehicle_type': reg['vehicle_type'],
        'entry_time': reg['entry_time'],
        'duration_hours': round(duration_hours, 2),
        'price_per_hour': reg['price_per_hour'],
        'parking_fee': round(parking_fee, 2),
        'fine_amount': round(fines_total, 2),
        'fines': [dict(f) for f in fine_details],
        'total': round(total, 2)
    })


@app.route('/api/pay', methods=['POST'])
def pay():
    """Process payment and open exit barrier."""
    data = request.get_json()
    registration_id = data.get('registration_id')
    parking_fee = data.get('parking_fee', 0)
    fine_amount = data.get('fine_amount', 0)
    total = data.get('total', 0)

    conn = get_db()

    reg = conn.execute(
        "SELECT r.*, s.slot_number FROM registrations r JOIN slots s ON r.slot_id = s.id WHERE r.id = ?",
        (registration_id,)
    ).fetchone()

    if not reg:
        conn.close()
        return jsonify({'error': 'Registration not found'}), 404

    reg = dict(reg)

    # Record payment
    conn.execute(
        "INSERT INTO payments (registration_id, parking_fee, fine_amount, total) VALUES (?, ?, ?, ?)",
        (registration_id, parking_fee, fine_amount, total)
    )

    # Deactivate registration and record exit time
    conn.execute(
        "UPDATE registrations SET exit_time = datetime('now', 'localtime'), is_active = 0 WHERE id = ?",
        (registration_id,)
    )

    # Free up the slot
    conn.execute("UPDATE slots SET is_available = 1 WHERE id = ?", (reg['slot_id'],))

    conn.commit()
    conn.close()

    notify_payment(reg['phone_no'], reg['vehicle_no'], total)

    return jsonify({
        'message': 'Payment successful! Barrier is now open.',
        'total_paid': total
    })


@app.route('/api/detect', methods=['POST'])
def detect():
    """Run YOLO detection on an uploaded parking image."""
    if 'image' not in request.files:
        return jsonify({'error': 'No image uploaded'}), 400

    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    # Save uploaded image
    upload_dir = os.path.join(app.static_folder, 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    filepath = os.path.join(upload_dir, file.filename)
    file.save(filepath)

    # Build current slot assignments
    conn = get_db()
    registrations = conn.execute("""
        SELECT r.*, s.slot_number
        FROM registrations r
        JOIN slots s ON r.slot_id = s.id
        WHERE r.is_active = 1
    """).fetchall()

    slot_assignments = {}
    for r in registrations:
        r = dict(r)
        slot_assignments[r['slot_number']] = {
            'vehicle_no': r['vehicle_no'],
            'registration_id': r['id'],
            'phone_no': r['phone_no'],
            'assigned_slot': r['slot_number'],
        }

    # Run detection
    results = detector.analyze_parking(filepath, slot_assignments)

    # Process violations
    for violation in results.get('violations', []):
        if violation['type'] == 'wrong_slot':
            new_slot = conn.execute(
                "SELECT * FROM slots WHERE slot_number = ?",
                (violation['actual_slot'],)
            ).fetchone()

            if new_slot:
                old_slot_row = conn.execute(
                    "SELECT slot_id FROM registrations WHERE id = ?",
                    (violation['registration_id'],)
                ).fetchone()
                if old_slot_row:
                    conn.execute("UPDATE slots SET is_available = 1 WHERE id = ?", (old_slot_row['slot_id'],))
                conn.execute("UPDATE slots SET is_available = 0 WHERE id = ?", (new_slot['id'],))
                conn.execute(
                    "UPDATE registrations SET slot_id = ? WHERE id = ?",
                    (new_slot['id'], violation['registration_id'])
                )
                notify_wrong_slot(
                    violation['phone_no'], violation['vehicle_no'],
                    violation['expected_slot'], violation['actual_slot']
                )

        elif violation['type'] == 'wrong_parking':
            fine_amount = 100.0
            conn.execute(
                "INSERT INTO fines (registration_id, fine_type, amount, message) VALUES (?, ?, ?, ?)",
                (violation['registration_id'], 'wrong_parking', fine_amount,
                 'Vehicle parked incorrectly - detected by camera')
            )
            notify_wrong_parking(
                violation['phone_no'], violation['vehicle_no'], fine_amount
            )

    conn.commit()
    conn.close()

    return jsonify(results)


@app.route('/api/simulate/wrong_slot', methods=['POST'])
def simulate_wrong_slot():
    """Simulate a wrong-slot violation for demo purposes."""
    data = request.get_json()
    vehicle_no = data.get('vehicle_no', '').strip().upper()
    actual_slot_number = data.get('actual_slot', '').strip().upper()

    conn = get_db()

    reg = conn.execute("""
        SELECT r.*, s.slot_number
        FROM registrations r
        JOIN slots s ON r.slot_id = s.id
        WHERE r.vehicle_no = ? AND r.is_active = 1
    """, (vehicle_no,)).fetchone()

    if not reg:
        conn.close()
        return jsonify({'error': 'No active registration found'}), 404

    reg = dict(reg)
    old_slot = reg['slot_number']

    new_slot = conn.execute(
        "SELECT * FROM slots WHERE slot_number = ?", (actual_slot_number,)
    ).fetchone()
    if not new_slot:
        conn.close()
        return jsonify({'error': f'Slot {actual_slot_number} does not exist'}), 400

    new_slot = dict(new_slot)

    # Swap slots
    conn.execute("UPDATE slots SET is_available = 1 WHERE id = ?", (reg['slot_id'],))
    conn.execute("UPDATE slots SET is_available = 0 WHERE id = ?", (new_slot['id'],))
    conn.execute("UPDATE registrations SET slot_id = ? WHERE id = ?", (new_slot['id'], reg['id']))

    conn.commit()
    conn.close()

    notify_wrong_slot(reg['phone_no'], reg['vehicle_no'], old_slot, actual_slot_number)

    return jsonify({
        'message': f"Slot changed from {old_slot} to {actual_slot_number}",
        'old_slot': old_slot,
        'new_slot': actual_slot_number
    })


@app.route('/api/simulate/wrong_parking', methods=['POST'])
def simulate_wrong_parking():
    """Simulate a wrong-parking fine for demo purposes."""
    data = request.get_json()
    vehicle_no = data.get('vehicle_no', '').strip().upper()
    fine_amount = data.get('fine_amount', 100.0)

    conn = get_db()

    reg = conn.execute("""
        SELECT r.*, s.slot_number
        FROM registrations r
        JOIN slots s ON r.slot_id = s.id
        WHERE r.vehicle_no = ? AND r.is_active = 1
    """, (vehicle_no,)).fetchone()

    if not reg:
        conn.close()
        return jsonify({'error': 'No active registration found'}), 404

    reg = dict(reg)

    conn.execute(
        "INSERT INTO fines (registration_id, fine_type, amount, message) VALUES (?, ?, ?, ?)",
        (reg['id'], 'wrong_parking', fine_amount,
         'Vehicle parked incorrectly - detected by camera')
    )

    conn.commit()
    conn.close()

    notify_wrong_parking(reg['phone_no'], reg['vehicle_no'], fine_amount)

    return jsonify({
        'message': f"Fine of Rs.{fine_amount} applied to {vehicle_no}",
        'fine_amount': fine_amount
    })


@app.route('/api/registrations', methods=['GET'])
def get_registrations():
    """Get all registrations, optionally only active ones."""
    active_only = request.args.get('active', 'false').lower() == 'true'
    conn = get_db()

    query = """
        SELECT r.*, s.slot_number, s.price_per_hour
        FROM registrations r
        JOIN slots s ON r.slot_id = s.id
    """
    if active_only:
        query += " WHERE r.is_active = 1"
    query += " ORDER BY r.entry_time DESC"

    regs = conn.execute(query).fetchall()
    conn.close()
    return jsonify([dict(r) for r in regs])


@app.route('/api/fines', methods=['GET'])
def get_fines():
    """Get all fine records."""
    conn = get_db()
    fines = conn.execute("""
        SELECT f.*, r.vehicle_no, r.phone_no
        FROM fines f
        JOIN registrations r ON f.registration_id = r.id
        ORDER BY f.created_at DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(f) for f in fines])


@app.route('/api/payments', methods=['GET'])
def get_payments():
    """Get all payment records."""
    conn = get_db()
    payments = conn.execute("""
        SELECT p.*, r.vehicle_no, r.phone_no
        FROM payments p
        JOIN registrations r ON p.registration_id = r.id
        ORDER BY p.paid_at DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(p) for p in payments])


@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get dashboard statistics."""
    conn = get_db()

    total_slots = conn.execute("SELECT COUNT(*) as c FROM slots").fetchone()['c']
    available = conn.execute("SELECT COUNT(*) as c FROM slots WHERE is_available = 1").fetchone()['c']
    active = conn.execute("SELECT COUNT(*) as c FROM registrations WHERE is_active = 1").fetchone()['c']
    revenue = conn.execute("SELECT COALESCE(SUM(total), 0) as t FROM payments").fetchone()['t']
    fines_count = conn.execute("SELECT COUNT(*) as c FROM fines").fetchone()['c']

    conn.close()

    return jsonify({
        'total_slots': total_slots,
        'available_slots': available,
        'occupied_slots': total_slots - available,
        'active_vehicles': active,
        'total_revenue': round(revenue, 2),
        'total_fines': fines_count
    })


if __name__ == '__main__':
    init_db()
    seed_slots()
    generate_qr_codes()
    print("\n  Smart Parking System started!")
    print("  Entry QR: http://127.0.0.1:5000/entry")
    print("  Exit QR:  http://127.0.0.1:5000/exit")
    print("  Admin:    http://127.0.0.1:5000/admin\n")
    app.run(debug=True, host='0.0.0.0', port=5000)
