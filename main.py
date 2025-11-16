import random
import pandas as pd
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
import argparse
import time
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def load_csv(file_path: str) -> dict[str, str]:
    """Load people from CSV and return a name-to-email mapping."""
    df = pd.read_csv(file_path)
    return {str(row['name']): str(row['mail']) for _, row in df.iterrows()}

def load_couples(file_path: str, name2email: dict[str, str]) -> set[tuple[str, str]]:
    """Load forbidden couples from CSV file and validate names.

    CSV format should have two columns: person1,person2
    Each row represents a couple that should not be paired together.

    Args:
        file_path: Path to the couples CSV file
        name2email: Dictionary mapping names to emails

    Raises:
        ValueError: If any name in couples doesn't match a person
    """
    df = pd.read_csv(file_path)
    couples = set()

    for row_num, row in enumerate(df.itertuples(index=False), start=1):
        # Store both orderings to check bidirectionally
        person1, person2 = str(row[0]), str(row[1])

        # Validate that both names exist in people
        if person1 not in name2email:
            raise ValueError(f"Row {row_num}: '{person1}' not found in people.csv")
        if person2 not in name2email:
            raise ValueError(f"Row {row_num}: '{person2}' not found in people.csv")

        couples.add((person1, person2))
        couples.add((person2, person1))
    return couples

def is_valid_assignment(pairs: list[tuple[str, str]], forbidden_couples: set[tuple[str, str]]) -> bool:
    """Check if the assignment has any forbidden couples."""
    for giver, receiver in pairs:
        if (giver, receiver) in forbidden_couples:
            return False
    return True

def generate_pairs(names: list[str], seed: int) -> list[tuple[str, str]]:
    """Generate Secret Santa pairs from a list of names."""
    sorted_names = sorted(names)
    random.Random(seed).shuffle(sorted_names)
    pairs = []
    for i in range(len(sorted_names)):
        giver = sorted_names[i]
        receiver = sorted_names[(i + 1) % len(sorted_names)]
        pairs.append((giver, receiver))
    return pairs

def generate_valid_pairs(names: list[str], seed: int, forbidden_couples: set[tuple[str, str]] | None = None, max_attempts: int = 10000) -> tuple[list[tuple[str, str]], int]:
    """Generate pairs, avoiding forbidden couples.

    Returns:
        Tuple of (pairs, final_seed)
    """
    if not forbidden_couples:
        return generate_pairs(names, seed), seed

    current_seed = seed
    for attempt in range(max_attempts):
        pairs = generate_pairs(names, current_seed)
        if is_valid_assignment(pairs, forbidden_couples):
            if attempt > 0:
                print(f"Found valid assignment after {attempt + 1} attempts")
            return pairs, current_seed
        current_seed += 1

    raise ValueError(f"Could not find valid assignment after {max_attempts} attempts. This might be impossible with the current constraints.")


def send_email(giver_name: str, giver_email: str, receiver_name: str, label: str = ""):
    """
    Send an email to the gift giver informing them of their Secret Santa recipient.

    Args:
        giver_name: Name of the person giving the gift
        giver_email: Email of the person giving the gift
        receiver_name: Name of the person receiving the gift
        label: Optional label to add to subject line (e.g., "TEST", "REAL")

    Required environment variables:
    - SMTP_HOST: SMTP server host (e.g., 'smtp.gmail.com')
    - SMTP_PORT: SMTP server port (e.g., 587 for TLS)
    - SMTP_USER: Email account username
    - SMTP_PASSWORD: Email account App Password
    - SENDER_EMAIL: Email address to send from
    - SENDER_NAME: Name to display as sender (optional, defaults to 'Secret Santa')
    """
    # Get SMTP configuration from environment variables
    smtp_host: str = os.getenv('SMTP_HOST', 'smtp.gmail.com')
    smtp_port = int(os.getenv('SMTP_PORT', '587'))
    smtp_user: str = os.getenv('SMTP_USER')
    smtp_password = os.getenv('SMTP_PASSWORD')
    sender_email = os.getenv('SENDER_EMAIL')
    sender_name = os.getenv('SENDER_NAME', 'Secret Santa')

    # Check if required credentials are set
    if not all([smtp_user, smtp_password, sender_email]):
        print(f"⚠️  Email credentials not configured. Would send to {giver_email}: You are giving a gift to {receiver_name}!")
        return

    # Create the email message
    message = MIMEMultipart('alternative')
    subject = '🎅 Your Secret Santa Assignment!'
    if label:
        subject = f'[{label}] {subject}'
    message['Subject'] = subject
    message['From'] = f"{sender_name} <{sender_email}>"
    message['To'] = giver_email

    # Create plain text version
    label_text = f"[{label}] " if label else ""
    text = f"""Hi {giver_name}!

{label_text}You are the Secret Santa for: {receiver_name}

Remember to keep it a secret!

Happy gifting! 🎁
"""

    # Create HTML version
    label_badge = f'<div style="background-color: #ff6b6b; color: white; padding: 5px 10px; border-radius: 5px; display: inline-block; margin-bottom: 10px; font-weight: bold;">{label}</div>' if label else ''
    html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; padding: 20px; background-color: #f5f5f5;">
        <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
          {label_badge}
          <h1 style="color: #c41e3a; text-align: center;">🎅 Secret Santa Assignment 🎁</h1>
          <p style="font-size: 16px; color: #333;">Hi <strong>{giver_name}</strong>!</p>
          <div style="background-color: #fff9e6; border-left: 4px solid #ffd700; padding: 15px; margin: 20px 0;">
            <p style="font-size: 18px; margin: 0;">You are the Secret Santa for:</p>
            <p style="font-size: 24px; font-weight: bold; color: #c41e3a; margin: 10px 0 0 0;">{receiver_name}</p>
          </div>
          <p style="font-size: 14px; color: #666; font-style: italic;">Remember to keep it a secret! 🤫</p>
          <p style="font-size: 16px; color: #333;">Happy gifting! 🎄</p>
        </div>
      </body>
    </html>
    """

    # Attach both plain text and HTML versions
    part1 = MIMEText(text, 'plain')
    part2 = MIMEText(html, 'html')
    message.attach(part1)
    message.attach(part2)

    try:
        # Connect to SMTP server and send email
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()  # Secure the connection
            server.login(smtp_user, smtp_password)
            server.sendmail(sender_email, giver_email, message.as_string())
        print(f"✓ Email sent to {giver_name} ({giver_email})")
    except Exception as e:
        print(f"✗ Failed to send email to {giver_name} ({giver_email}): {e}")


def main():
    parser = argparse.ArgumentParser(
        description='Secret Santa pair generator and email sender',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                              # Generate and display pairs (random seed)
  %(prog)s --send                       # Generate pairs and send emails
  %(prog)s --send --label TEST          # Send test emails with TEST label
  %(prog)s --send --label REAL          # Send real emails with REAL label
  %(prog)s --seed 123                   # Use specific seed for reproducible pairs
  %(prog)s --csv people.csv             # Use custom CSV file
  %(prog)s --couples couples.csv        # Avoid pairing couples together
  %(prog)s --couples couples.csv --send # Send with couple constraints
        """
    )

    parser.add_argument(
        '--send',
        action='store_true',
        help='Send emails to all participants'
    )

    parser.add_argument(
        '--csv',
        type=str,
        default='people.csv',
        help='Path to CSV file with participants (default: people.csv)'
    )

    parser.add_argument(
        '--seed',
        type=int,
        default=None,
        help='Random seed for pair generation (default: random based on current time)'
    )

    parser.add_argument(
        '--label',
        type=str,
        default='',
        help='Label to add to email subject and body (e.g., "TEST", "REAL", "2024")'
    )

    parser.add_argument(
        '--couples',
        type=str,
        default=None,
        help='Path to CSV file with forbidden couples (two columns: person1,person2)'
    )

    args = parser.parse_args()

    # Use current time in milliseconds as seed if not provided
    seed = args.seed if args.seed is not None else int(time.time() * 1000)

    # Load people (name to email mapping)
    name2email = load_csv(args.csv)
    names = list(name2email.keys())

    # Load forbidden couples if provided
    forbidden_couples = None
    if args.couples:
        forbidden_couples = load_couples(args.couples, name2email)
        print(f"Loaded {len(forbidden_couples) // 2} forbidden couple(s)")

    # Generate pairs, avoiding forbidden couples
    pairs, final_seed = generate_valid_pairs(names, seed, forbidden_couples)
    pairs.sort(key=lambda pair: pair[0])

    # Display the pairs
    label_display = f" [{args.label}]" if args.label else ""
    print(f"Secret Santa Pairs{label_display} (seed: {'****' if args.send else final_seed}):")
    print("=" * 40)
    if not args.send:
        for giver_name, receiver_name in pairs:
            print(f"{giver_name} -> {receiver_name}")

    # Send emails if requested
    if args.send:
        print("\n" + "=" * 40)
        if args.label:
            print(f"Sending emails with label: {args.label}")
        else:
            print("Sending emails...")
        for giver_name, receiver_name in pairs:
            giver_email = name2email[giver_name]
            send_email(giver_name, giver_email, receiver_name, args.label)
        print("\n✅ All emails sent!")
    else:
        print("\n" + "=" * 40)
        print("To send emails, run: python3 main.py --send")

if __name__ == "__main__":
    main()