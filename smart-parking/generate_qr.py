import os

try:
    import qrcode
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False


def generate_qr_codes(host='127.0.0.1', port=5000):
    """Generate QR codes for entry and exit gates."""
    if not QR_AVAILABLE:
        print("Warning: qrcode library not installed. Skipping QR generation.")
        return

    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
    os.makedirs(static_dir, exist_ok=True)

    # Entry QR
    entry_url = f"http://{host}:{port}/entry"
    entry_qr = qrcode.make(entry_url)
    entry_qr.save(os.path.join(static_dir, 'entry_qr.png'))
    print(f"  Entry QR saved -> {entry_url}")

    # Exit QR
    exit_url = f"http://{host}:{port}/exit"
    exit_qr = qrcode.make(exit_url)
    exit_qr.save(os.path.join(static_dir, 'exit_qr.png'))
    print(f"  Exit QR saved  -> {exit_url}")


if __name__ == '__main__':
    generate_qr_codes()
