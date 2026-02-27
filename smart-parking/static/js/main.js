// ============ UTILITY FUNCTIONS ============

const API = {
    async get(url) {
        const res = await fetch(url);
        return res.json();
    },
    async post(url, data) {
        const res = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        return res.json();
    },
    async upload(url, formData) {
        const res = await fetch(url, {
            method: 'POST',
            body: formData
        });
        return res.json();
    }
};

function showAlert(container, message, type = 'success') {
    const existing = container.querySelector('.alert');
    if (existing) existing.remove();
    const div = document.createElement('div');
    div.className = `alert alert-${type}`;
    div.textContent = message;
    container.prepend(div);
    setTimeout(() => div.remove(), 5000);
}

function formatCurrency(amount) {
    return `Rs.${parseFloat(amount).toFixed(2)}`;
}

function formatDateTime(dt) {
    if (!dt) return '-';
    return new Date(dt.replace(' ', 'T')).toLocaleString('en-IN');
}


// ============ REGISTER PAGE (Entry Gate) ============

function initRegisterPage() {
    const form = document.getElementById('register-form');
    const slotsSection = document.getElementById('slots-section');
    const slotsGrid = document.getElementById('slots-grid');
    const submitBtn = document.getElementById('submit-btn');
    const barrierContainer = document.getElementById('barrier-container');
    const typeOptions = document.querySelectorAll('.type-option');

    let selectedType = null;
    let selectedSlot = null;

    // Vehicle type selection
    typeOptions.forEach(opt => {
        opt.addEventListener('click', () => {
            typeOptions.forEach(o => o.classList.remove('selected'));
            opt.classList.add('selected');
            selectedType = opt.dataset.type;
            document.getElementById('vehicle-type').value = selectedType;
            selectedSlot = null;
            submitBtn.disabled = true;
            loadSlots(selectedType);
        });
    });

    async function loadSlots(type) {
        slotsSection.classList.remove('hidden');
        slotsGrid.innerHTML = '<p style="color: var(--text-light);">Loading available slots...</p>';

        const slots = await API.get(`/api/slots?type=${type}`);

        if (slots.length === 0) {
            slotsGrid.innerHTML = '<p class="alert alert-error">No available slots for this vehicle type.</p>';
            return;
        }

        slotsGrid.innerHTML = '';
        slots.forEach(slot => {
            const div = document.createElement('div');
            div.className = `slot ${slot.is_available ? 'available' : 'occupied'}`;
            div.innerHTML = `
                <div class="slot-number">${slot.slot_number}</div>
                <div class="slot-type">${formatCurrency(slot.price_per_hour)}/hr</div>
            `;

            if (slot.is_available) {
                div.addEventListener('click', () => {
                    slotsGrid.querySelectorAll('.slot').forEach(s => s.classList.remove('selected'));
                    div.classList.add('selected');
                    selectedSlot = slot;
                    document.getElementById('selected-slot').value = slot.id;
                    submitBtn.disabled = false;
                });
            }

            slotsGrid.appendChild(div);
        });
    }

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const vehicleNo = document.getElementById('vehicle-no').value.trim();
        const phoneNo = document.getElementById('phone-no').value.trim();

        if (!vehicleNo || !phoneNo || !selectedType || !selectedSlot) {
            showAlert(form, 'Please fill all fields and select a slot', 'error');
            return;
        }

        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="spinner"></span> Registering...';

        const result = await API.post('/api/register', {
            vehicle_no: vehicleNo,
            phone_no: phoneNo,
            slot_id: selectedSlot.id,
            vehicle_type: selectedType
        });

        if (result.error) {
            showAlert(form, result.error, 'error');
            submitBtn.disabled = false;
            submitBtn.textContent = 'Register & Enter';
            return;
        }

        // Show success + barrier animation
        document.getElementById('register-form-card').classList.add('hidden');
        barrierContainer.classList.add('show');
        document.getElementById('success-slot').textContent = result.slot_number;
        document.getElementById('success-vehicle').textContent = result.vehicle_no;
        document.getElementById('success-price').textContent = formatCurrency(result.price_per_hour) + '/hr';

        setTimeout(() => {
            document.getElementById('barrier').classList.add('open');
            document.getElementById('barrier-status').textContent = 'Barrier Open - Please Enter';
            document.getElementById('barrier-status').style.color = '#16a34a';
        }, 500);
    });
}


// ============ EXIT PAGE ============

function initExitPage() {
    const lookupForm = document.getElementById('lookup-form');
    const billSection = document.getElementById('bill-section');
    const barrierContainer = document.getElementById('barrier-container');

    let checkoutData = null;

    lookupForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const vehicleNo = document.getElementById('exit-vehicle-no').value.trim();
        if (!vehicleNo) {
            showAlert(lookupForm, 'Please enter your vehicle number', 'error');
            return;
        }

        const lookupBtn = document.getElementById('lookup-btn');
        lookupBtn.disabled = true;
        lookupBtn.innerHTML = '<span class="spinner"></span> Looking up...';

        const result = await API.post('/api/checkout', { vehicle_no: vehicleNo });

        lookupBtn.disabled = false;
        lookupBtn.textContent = 'Look Up';

        if (result.error) {
            showAlert(lookupForm, result.error, 'error');
            return;
        }

        checkoutData = result;
        displayBill(result);
    });

    function displayBill(data) {
        billSection.classList.remove('hidden');

        document.getElementById('bill-vehicle').textContent = data.vehicle_no;
        document.getElementById('bill-slot').textContent = data.slot_number;
        document.getElementById('bill-type').textContent = data.vehicle_type;
        document.getElementById('bill-entry').textContent = formatDateTime(data.entry_time);
        document.getElementById('bill-duration').textContent = `${data.duration_hours} hours`;
        document.getElementById('bill-rate').textContent = formatCurrency(data.price_per_hour) + '/hr';
        document.getElementById('bill-parking-fee').textContent = formatCurrency(data.parking_fee);
        document.getElementById('bill-fine').textContent = formatCurrency(data.fine_amount);
        document.getElementById('bill-total').textContent = formatCurrency(data.total);

        // Show fine details if any
        const fineDetails = document.getElementById('fine-details');
        if (data.fines && data.fines.length > 0) {
            fineDetails.classList.remove('hidden');
            fineDetails.innerHTML = '<h4 style="margin-bottom: 0.5rem;">Fines Applied:</h4>';
            data.fines.forEach(fine => {
                const label = fine.fine_type === 'wrong_slot' ? 'Wrong Slot' : 'Wrong Parking';
                fineDetails.innerHTML += `
                    <div class="alert alert-error">
                        ${label}: ${formatCurrency(fine.amount)} - ${fine.message || 'Violation detected'}
                    </div>
                `;
            });
        } else {
            fineDetails.classList.add('hidden');
            fineDetails.innerHTML = '';
        }
    }

    document.getElementById('pay-btn').addEventListener('click', async () => {
        if (!checkoutData) return;

        const payBtn = document.getElementById('pay-btn');
        payBtn.disabled = true;
        payBtn.innerHTML = '<span class="spinner"></span> Processing Payment...';

        const result = await API.post('/api/pay', {
            registration_id: checkoutData.registration_id,
            parking_fee: checkoutData.parking_fee,
            fine_amount: checkoutData.fine_amount,
            total: checkoutData.total
        });

        if (result.error) {
            showAlert(billSection, result.error, 'error');
            payBtn.disabled = false;
            payBtn.textContent = 'Pay & Exit';
            return;
        }

        // Show barrier animation
        billSection.classList.add('hidden');
        lookupForm.parentElement.classList.add('hidden');
        barrierContainer.classList.add('show');
        document.getElementById('paid-amount').textContent = formatCurrency(result.total_paid);

        setTimeout(() => {
            document.getElementById('barrier').classList.add('open');
            document.getElementById('barrier-status').textContent = 'Barrier Open - Have a Safe Journey!';
            document.getElementById('barrier-status').style.color = '#16a34a';
        }, 500);
    });
}


// ============ ADMIN PAGE ============

function initAdminPage() {
    // Tab switching
    document.querySelectorAll('.tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            tab.classList.add('active');
            document.getElementById(tab.dataset.tab).classList.add('active');
        });
    });

    // Initial data load
    loadStats();
    loadSlots();
    loadRegistrations();
    loadFines();
    loadPayments();

    // Auto-refresh every 10s
    setInterval(() => {
        loadStats();
        loadSlots();
        loadRegistrations();
    }, 10000);

    // Detection upload
    const uploadZone = document.getElementById('upload-zone');
    const fileInput = document.getElementById('detection-file');
    if (uploadZone) {
        uploadZone.addEventListener('click', () => fileInput.click());
        fileInput.addEventListener('change', handleDetectionUpload);
    }

    // Simulation buttons
    const wsBtn = document.getElementById('sim-wrong-slot-btn');
    const wpBtn = document.getElementById('sim-wrong-parking-btn');
    if (wsBtn) wsBtn.addEventListener('click', simulateWrongSlot);
    if (wpBtn) wpBtn.addEventListener('click', simulateWrongParking);
}

async function loadStats() {
    const stats = await API.get('/api/stats');
    document.getElementById('stat-total').textContent = stats.total_slots;
    document.getElementById('stat-available').textContent = stats.available_slots;
    document.getElementById('stat-occupied').textContent = stats.occupied_slots;
    document.getElementById('stat-revenue').textContent = formatCurrency(stats.total_revenue);
}

async function loadSlots() {
    const slots = await API.get('/api/slots');
    const grid = document.getElementById('admin-slots-grid');
    if (!grid) return;

    grid.innerHTML = '';
    slots.forEach(slot => {
        const div = document.createElement('div');
        div.className = `slot ${slot.is_available ? 'available' : 'occupied'}`;
        div.innerHTML = `
            <div class="slot-number">${slot.slot_number}</div>
            <div class="slot-type">${slot.slot_type}</div>
        `;
        grid.appendChild(div);
    });
}

async function loadRegistrations() {
    const regs = await API.get('/api/registrations');
    const tbody = document.getElementById('registrations-body');
    if (!tbody) return;

    tbody.innerHTML = '';
    regs.forEach(reg => {
        tbody.innerHTML += `
            <tr>
                <td>${reg.vehicle_no}</td>
                <td>${reg.phone_no}</td>
                <td>${reg.slot_number}</td>
                <td>${reg.vehicle_type}</td>
                <td>${formatDateTime(reg.entry_time)}</td>
                <td>${reg.exit_time ? formatDateTime(reg.exit_time) : '-'}</td>
                <td><span class="badge ${reg.is_active ? 'badge-success' : 'badge-danger'}">
                    ${reg.is_active ? 'Active' : 'Exited'}
                </span></td>
            </tr>
        `;
    });

    // Update simulation vehicle dropdowns
    const activeRegs = regs.filter(r => r.is_active);
    document.querySelectorAll('.sim-vehicle-select').forEach(select => {
        const current = select.value;
        select.innerHTML = '<option value="">Select Vehicle</option>';
        activeRegs.forEach(r => {
            select.innerHTML += `<option value="${r.vehicle_no}">${r.vehicle_no} (${r.slot_number})</option>`;
        });
        select.value = current;
    });
}

async function loadFines() {
    const fines = await API.get('/api/fines');
    const tbody = document.getElementById('fines-body');
    if (!tbody) return;

    tbody.innerHTML = '';
    fines.forEach(fine => {
        tbody.innerHTML += `
            <tr>
                <td>${fine.vehicle_no}</td>
                <td><span class="badge badge-warning">${fine.fine_type}</span></td>
                <td>${formatCurrency(fine.amount)}</td>
                <td>${fine.message || '-'}</td>
                <td>${formatDateTime(fine.created_at)}</td>
            </tr>
        `;
    });
}

async function loadPayments() {
    const payments = await API.get('/api/payments');
    const tbody = document.getElementById('payments-body');
    if (!tbody) return;

    tbody.innerHTML = '';
    payments.forEach(p => {
        tbody.innerHTML += `
            <tr>
                <td>${p.vehicle_no}</td>
                <td>${formatCurrency(p.parking_fee)}</td>
                <td>${formatCurrency(p.fine_amount)}</td>
                <td><strong>${formatCurrency(p.total)}</strong></td>
                <td>${formatDateTime(p.paid_at)}</td>
            </tr>
        `;
    });
}

async function handleDetectionUpload() {
    const fileInput = document.getElementById('detection-file');
    const file = fileInput.files[0];
    if (!file) return;

    const resultsDiv = document.getElementById('detection-results');
    resultsDiv.innerHTML = '<p style="color: var(--text-light);">Running YOLO detection...</p>';

    const formData = new FormData();
    formData.append('image', file);

    const result = await API.upload('/api/detect', formData);

    let html = '<h4 style="margin-bottom: 0.75rem;">Detection Results:</h4>';

    if (result.detections && result.detections.length > 0) {
        html += '<div class="alert alert-info">';
        html += `Found ${result.detections.length} vehicle(s):<br>`;
        result.detections.forEach((det, i) => {
            html += `${i + 1}. ${det.class} (${det.type}) - Confidence: ${(det.confidence * 100).toFixed(1)}%`;
            if (det.plate) html += ` - Plate: ${det.plate}`;
            if (det.simulated) html += ' [Simulated]';
            html += '<br>';
        });
        html += '</div>';
    } else {
        html += '<div class="alert alert-error">No vehicles detected in the image.</div>';
    }

    if (result.violations && result.violations.length > 0) {
        html += '<h4 style="margin: 0.75rem 0;">Violations Found:</h4>';
        result.violations.forEach(v => {
            if (v.type === 'wrong_slot') {
                html += `<div class="alert alert-error">Wrong Slot: ${v.vehicle_no} - Expected ${v.expected_slot}, found in ${v.actual_slot}. Slot updated & SMS sent.</div>`;
            } else {
                html += `<div class="alert alert-error">Wrong Parking: ${v.vehicle_no} - Parked incorrectly! Fine applied & SMS sent.</div>`;
            }
        });
    }

    resultsDiv.innerHTML = html;

    // Refresh data
    loadStats();
    loadSlots();
    loadRegistrations();
    loadFines();
}

async function simulateWrongSlot() {
    const vehicleNo = document.getElementById('sim-ws-vehicle').value;
    const actualSlot = document.getElementById('sim-ws-slot').value.trim().toUpperCase();

    if (!vehicleNo || !actualSlot) {
        alert('Please select a vehicle and enter the actual slot number');
        return;
    }

    const result = await API.post('/api/simulate/wrong_slot', {
        vehicle_no: vehicleNo,
        actual_slot: actualSlot
    });

    const resultsDiv = document.getElementById('simulation-results');
    if (result.error) {
        resultsDiv.innerHTML = `<div class="alert alert-error">${result.error}</div>`;
    } else {
        resultsDiv.innerHTML = `<div class="alert alert-success">${result.message} - SMS notification sent!</div>`;
    }

    loadStats();
    loadSlots();
    loadRegistrations();
}

async function simulateWrongParking() {
    const vehicleNo = document.getElementById('sim-wp-vehicle').value;
    const fineAmount = document.getElementById('sim-wp-fine').value || 100;

    if (!vehicleNo) {
        alert('Please select a vehicle');
        return;
    }

    const result = await API.post('/api/simulate/wrong_parking', {
        vehicle_no: vehicleNo,
        fine_amount: parseFloat(fineAmount)
    });

    const resultsDiv = document.getElementById('simulation-results');
    if (result.error) {
        resultsDiv.innerHTML = `<div class="alert alert-error">${result.error}</div>`;
    } else {
        resultsDiv.innerHTML = `<div class="alert alert-success">${result.message} - SMS notification sent!</div>`;
    }

    loadStats();
    loadFines();
    loadRegistrations();
}


// ============ INIT ============

document.addEventListener('DOMContentLoaded', () => {
    const path = window.location.pathname;

    if (path === '/entry') initRegisterPage();
    else if (path === '/exit') initExitPage();
    else if (path === '/admin' || path === '/') initAdminPage();
});
