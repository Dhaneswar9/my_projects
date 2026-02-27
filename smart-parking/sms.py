from datetime import datetime


def send_sms(phone_no, message):
    """Simulate sending SMS by logging to console."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{'='*50}")
    print(f"  SMS NOTIFICATION")
    print(f"  To: {phone_no}")
    print(f"  Time: {timestamp}")
    print(f"  Message: {message}")
    print(f"{'='*50}\n")
    return True


def notify_wrong_slot(phone_no, vehicle_no, old_slot, new_slot):
    """Notify customer that their slot was changed."""
    message = (
        f"Dear Customer, your vehicle ({vehicle_no}) was found parked in slot {new_slot} "
        f"instead of your reserved slot {old_slot}. We have updated your reservation to "
        f"slot {new_slot}. Thank you for using Smart Parking."
    )
    return send_sms(phone_no, message)


def notify_wrong_parking(phone_no, vehicle_no, fine_amount):
    """Notify customer about wrong parking fine."""
    message = (
        f"Dear Customer, your vehicle ({vehicle_no}) is parked incorrectly. "
        f"A fine of Rs.{fine_amount:.2f} has been applied to your account. "
        f"Please park properly to avoid further fines."
    )
    return send_sms(phone_no, message)


def notify_payment(phone_no, vehicle_no, total):
    """Notify customer about successful payment."""
    message = (
        f"Dear Customer, payment of Rs.{total:.2f} received for vehicle ({vehicle_no}). "
        f"Thank you for using Smart Parking. Have a safe journey!"
    )
    return send_sms(phone_no, message)
