# -*- coding: utf-8 -*-
from django.conf import settings
from .models import User, SystemSettings, Transaction, WithdrawalRequest
import requests
import threading
import time
import json
from decimal import Decimal
from django.db.models import Sum

# State management for broadcast
admin_broadcast_state = {}

# --- Direct API call functions using 'requests' ---
def send_telegram_api(method, data=None, json_payload=None, files=None):
    """A synchronous function to send requests to Telegram Bot API."""
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    try:
        if json_payload:
            response = requests.post(url, json=json_payload, timeout=10)
        elif files:
            response = requests.post(url, data=data, files=files, timeout=10)
        else:
            response = requests.post(url, data=data, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"--- Telegram API Error ---")
        print(f"Method: {method}")
        print(f"Error: {e}")
        if e.response is not None:
            print(f"Response Status Code: {e.response.status_code}")
            try:
                print(f"Response JSON: {e.response.json()}")
            except json.JSONDecodeError:
                print(f"Response Text: {e.response.text}")
        print(f"--------------------------")
        return None

def broadcast_to_users_sync(admin_chat_id, broadcast_content, photo_file_id, video_file_id):
    """
    This synchronous function runs in a separate thread to send broadcast messages
    using direct API calls, preventing the web server from blocking.
    """
    all_users = list(User.objects.all())
    success_count = 0
    for user in all_users:
        try:
            payload = {"chat_id": user.telegram_id, "caption": broadcast_content}
            method = None
            if photo_file_id:
                payload["photo"] = photo_file_id
                method = "sendPhoto"
            elif video_file_id:
                payload["video"] = video_file_id
                method = "sendVideo"
            elif broadcast_content:
                payload = {"chat_id": user.telegram_id, "text": broadcast_content}
                method = "sendMessage"
            
            if method:
                send_telegram_api(method, json_payload=payload)
                success_count += 1
            
            time.sleep(0.1)  # Rate limiting
        except Exception as e:
            print(f"Failed to send broadcast to {user.telegram_id}: {e}")
    
    # Send a final report to the admin
    report_payload = {
        "chat_id": admin_chat_id,
        "text": f"Broadcast finished. Sent to {success_count} out of {len(all_users)} users."
    }
    send_telegram_api("sendMessage", json_payload=report_payload)

def handle_update(update_data):
    """Synchronously handles updates from Telegram."""
    if 'callback_query' in update_data:
        handle_callback_query(update_data['callback_query'])
        return

    if 'message' not in update_data:
        return

    message = update_data['message']
    user_id = message['from']['id']
    chat_id = message['chat']['id']

    # Check if the user is in broadcast mode
    if admin_broadcast_state.get(user_id):
        broadcast_content = message.get('text')
        photo_file_id = message['photo'][-1]['file_id'] if message.get('photo') else None
        video_file_id = message['video']['file_id'] if message.get('video') else None
        
        if message.get('caption'):
            broadcast_content = message.get('caption')

        if broadcast_content or photo_file_id or video_file_id:
            send_telegram_api("sendMessage", json_payload={
                "chat_id": chat_id,
                "text": "Broadcast started... I will send you a report when it's done."
            })
            
            thread = threading.Thread(
                target=broadcast_to_users_sync,
                args=(user_id, broadcast_content, photo_file_id, video_file_id)
            )
            thread.start()
        else:
            send_telegram_api("sendMessage", json_payload={
                "chat_id": chat_id,
                "text": "Broadcast cancelled. No message content received."
            })

        del admin_broadcast_state[user_id]
        return

    text = message.get('text', '')
    if text.startswith('/start'):
        username = message['from'].get('username')
        first_name = message['from'].get('first_name')

        user, created = User.objects.get_or_create(
            telegram_id=str(user_id),
            defaults={'username': username, 'first_name': first_name}
        )

        if created:
            parts = text.split(' ')
            if len(parts) > 1:
                start_param = parts[1]
                try:
                    referrer = User.objects.get(ref_code=start_param)
                    user.referrer = referrer
                    user.save()
                    send_telegram_api("sendMessage", json_payload={
                        "chat_id": referrer.telegram_id,
                        "text": f"You have a new referral: {user.first_name or user.username}!"
                    })
                except User.DoesNotExist:
                    pass

        # New welcome message and buttons as per screenshot
        welcome_caption = (
            "👋 Welcome to TaskTon!\n"
            "Complete tasks. Earn rewards. Invite friends.\n"
            "Ready to start your mission?"
        )
        
        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "🌟 Star Earning", "web_app": {"url": settings.TELEGRAM_MINI_APP_URL}},
                    {"text": "😊 Channel", "url": "https://t.me/TaskTonboto"}
                ]
            ]
        }
        
        try:
            # Open the image file from the static directory and send it directly
            with open('static/bot/bot.jpg', 'rb') as photo_file:
                send_telegram_api("sendPhoto", data={
                    "chat_id": chat_id,
                    "caption": welcome_caption,
                    "reply_markup": json.dumps(keyboard)
                }, files={'photo': photo_file})
        except FileNotFoundError:
            # Fallback to sending a text message if the image is not found
            send_telegram_api("sendMessage", json_payload={
                "chat_id": chat_id,
                "text": welcome_caption,
                "reply_markup": json.dumps(keyboard)
            })

    elif text.startswith('/broadcast'):
        system_settings = SystemSettings.objects.first()
        admin_ids = system_settings.get_admin_id_list() if system_settings else []

        if user_id in admin_ids:
            admin_broadcast_state[user_id] = True
            send_telegram_api("sendMessage", json_payload={
                "chat_id": chat_id,
                "text": "Please send the message you want to broadcast. It can be text, a photo, a video, or a media with a caption.",
                "reply_markup": json.dumps({"force_reply": True, "selective": True})
            })
        else:
            send_telegram_api("sendMessage", json_payload={
                "chat_id": chat_id,
                "text": "You are not an admin."
            })

    elif text.startswith('/withdraw'):
        user = User.objects.get(telegram_id=str(user_id))
        parts = text.split(' ')
        if len(parts) == 3:
            try:
                amount = Decimal(parts[1])
                wallet_address = parts[2]

                if amount <= 0:
                    send_telegram_api("sendMessage", json_payload={
                        "chat_id": chat_id,
                        "text": "Withdrawal amount must be positive."
                    })
                    return

                if user.balance < amount:
                    send_telegram_api("sendMessage", json_payload={
                        "chat_id": chat_id,
                        "text": f"Insufficient balance. Your withdrawable balance is {user.balance} USDT."
                    })
                    return

                system_settings = SystemSettings.objects.first()
                if not system_settings:
                    send_telegram_api("sendMessage", json_payload={
                        "chat_id": chat_id,
                        "text": "System settings not configured. Cannot process withdrawal."
                    })
                    return

                # Calculate USD equivalent (assuming 'amount' from command is points)
                usd_amount = amount * system_settings.point_rate_usd

                # Fetch live TON price (need to import get_ton_price from views)
                # For now, we'll assume a placeholder or add the import.
                # Since bot.py doesn't have direct access to get_ton_price, we'll need to refactor or get it here.
                # For simplicity, let's add a placeholder for now and note it for refactoring.
                # In a real scenario, get_ton_price should be in a shared utility or passed.
                # For this task, I will add a simplified version here.
                try:
                    response = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd")
                    response.raise_for_status()
                    data = response.json()
                    ton_price_usd = Decimal(str(data.get('the-open-network', {}).get('usd', 0)))
                except requests.exceptions.RequestException as e:
                    print(f"Error fetching TON price in bot: {e}")
                    ton_price_usd = Decimal('0.00')

                if ton_price_usd == Decimal('0.00'):
                    send_telegram_api("sendMessage", json_payload={
                        "chat_id": chat_id,
                        "text": "Could not fetch live TON price. Please try again later."
                    })
                    return

                ton_amount = usd_amount / ton_price_usd if ton_price_usd > 0 else Decimal('0.00')

                withdrawal_request = WithdrawalRequest.objects.create(
                    user=user,
                    amount=amount, # This is points
                    usd_equivalent=usd_amount,
                    ton_equivalent=ton_amount,
                    method='TON', # Assuming TON for /withdraw command
                    account_details=wallet_address,
                    status='pending'
                )
                send_withdrawal_request_to_admin(withdrawal_request)

                send_telegram_api("sendMessage", json_payload={
                    "chat_id": chat_id,
                    "text": f"Your withdrawal request for {amount} points (${usd_amount:.2f} / {ton_amount:.4f} TON) to {wallet_address} has been submitted and is awaiting admin approval."
                })

            except User.DoesNotExist:
                send_telegram_api("sendMessage", json_payload={
                    "chat_id": chat_id,
                    "text": "User not found. Please start the bot with /start."
                })
            except Decimal.InvalidOperation:
                send_telegram_api("sendMessage", json_payload={
                    "chat_id": chat_id,
                    "text": "Invalid amount. Please provide a valid number for withdrawal."
                })
            except Exception as e:
                print(f"Error processing withdrawal: {e}")
                send_telegram_api("sendMessage", json_payload={
                    "chat_id": chat_id,
                    "text": "An unexpected error occurred while processing your withdrawal. Please try again later."
                })
        else:
            send_telegram_api("sendMessage", json_payload={
                "chat_id": chat_id,
                "text": "Invalid /withdraw command format. Please use: /withdraw <amount> <wallet_address>"
            })

def handle_callback_query(callback_query):
    query_data = callback_query['data']
    admin_user_id = callback_query['from']['id']
    message_id = callback_query['message']['message_id']
    chat_id = callback_query['message']['chat']['id']

    system_settings = SystemSettings.objects.first()
    admin_ids = system_settings.get_admin_id_list() if system_settings else []

    if admin_user_id not in admin_ids:
        send_telegram_api("answerCallbackQuery", json_payload={
            "callback_query_id": callback_query['id'],
            "text": "You are not authorized to perform this action."
        })
        return

    action, withdrawal_id = query_data.split('_', 2)[0], query_data.split('_', 2)[2]

    try:
        withdrawal_request = WithdrawalRequest.objects.get(id=withdrawal_id)
    except WithdrawalRequest.DoesNotExist:
        send_telegram_api("answerCallbackQuery", json_payload={
            "callback_query_id": callback_query['id'],
            "text": "This withdrawal request does not exist."
        })
        return

    user = withdrawal_request.user
    new_status = ""
    user_message = ""

    if action == "confirm":
        if withdrawal_request.status == 'pending':
            api_key = getattr(system_settings, 'payout_api_key', None)
            if not api_key:
                new_status = "API Key not set"
                user_message = "Withdrawal could not be processed due to a system error (API Key not set)."
                print("Payout API Key is not set in SystemSettings.")
            else:
                # Use TON equivalent for payout
                amount_in_ton = withdrawal_request.ton_equivalent
                
                # OxaPay API details
                url = 'https://api.oxapay.com/v1/payout'
                data = {
                    "address": withdrawal_request.account_details,
                    "amount": float(amount_in_ton), # Convert Decimal to float for JSON
                    "currency": "TON", # Assuming TON as the currency for payout
                    "network": withdrawal_request.method, # Use the method specified in the request (e.g., 'TON')
                    "description": f"Withdrawal for user {user.telegram_id}, Request ID #{withdrawal_request.id}"
                }
                headers = {
                    'payout_api_key': api_key,
                    'Content-Type': 'application/json'
                }
                print(f"Sending OxaPay payout request to {url} with data: {json.dumps(data)} and headers: {headers}")
                try:
                    response = requests.post(url, data=json.dumps(data), headers=headers, timeout=15)
                    response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
                    result = response.json()
                    print(f"OxaPay Payout API Response: {result}")
                except requests.exceptions.RequestException as e:
                    print(f"OxaPay Payout API Request Error: {e}")
                    if e.response is not None:
                        print(f"OxaPay Payout API Response Status Code: {e.response.status_code}")
                        try:
                            print(f"OxaPay Payout API Response JSON: {e.response.json()}")
                        except json.JSONDecodeError:
                            print(f"OxaPay Payout API Response Text: {e.response.text}")
                    result = {"status": "error", "message": f"API request failed: {e}"} # Mimic error structure
                except json.JSONDecodeError as e:
                    print(f"OxaPay Payout API JSON Decode Error: {e} - Response text: {response.text}")
                    result = {"status": "error", "message": f"API response not valid JSON: {e}"} # Mimic error structure

                if result.get("status") == 200 and result.get("data", {}).get("status") == "processing":
                    # Deduct points from user's balance upon admin confirmation
                    # The points were already deducted in views.py, so no need to deduct again here.
                    # Just update the withdrawal request status.
                    withdrawal_request.status = 'completed'
                    withdrawal_request.track_id = result.get("data", {}).get("track_id")
                    withdrawal_request.save()

                    # Create a transaction record upon successful admin confirmation and payout
                    # This transaction should reflect the points deducted, which was already done in views.py
                    # If we want to record the TON amount, we might need a new transaction type or field.
                    # For now, assuming the initial points deduction is the primary transaction.
                    
                    new_status = "✅ Paid"
                    user_message = (
                        f"Your withdrawal request of {withdrawal_request.amount} points "
                        f"(${withdrawal_request.usd_equivalent:.2f} / {withdrawal_request.ton_equivalent:.4f} TON) "
                        f"has been approved and is now completed. Track ID: {withdrawal_request.track_id}"
                    )
                else:
                    new_status = "API Error"
                    user_message = (
                        f"Your withdrawal request of {withdrawal_request.amount} points "
                        f"(${withdrawal_request.usd_equivalent:.2f} / {withdrawal_request.ton_equivalent:.4f} TON) "
                        f"could not be processed by the payout system. Please contact support. "
                        f"Error: {result.get('message', 'Unknown API error')}"
                    )
        else:
            new_status = "Already Processed"
    elif action == "reject":
        if withdrawal_request.status == 'pending':
            withdrawal_request.status = 'rejected'
            withdrawal_request.save()
            # Return points to user balance only if rejected
            user.balance += withdrawal_request.amount
            user.save()
            new_status = "❌ Rejected"
            user_message = (
                f"Your withdrawal request of {withdrawal_request.amount} points "
                f"(${withdrawal_request.usd_equivalent:.2f} / {withdrawal_request.ton_equivalent:.4f} TON) "
                f"has been rejected. The points have been returned to your balance."
            )
        else:
            new_status = "Already Processed"

    if user_message:
        send_telegram_api("sendMessage", json_payload={
            "chat_id": user.telegram_id,
            "text": user_message
        })

    total_referred = user.referrals.count()
    referral_bonus = Transaction.objects.filter(user=user, transaction_type='referral_bonus').aggregate(total=Sum('amount'))['total'] or 0
    total_withdrawn = WithdrawalRequest.objects.filter(user=user, status='completed').aggregate(total=Sum('usd_equivalent'))['total'] or 0

    updated_message_text = (
        f"Withdrawal Request\n\n"
        f"User: {user.first_name or user.username}\n"
        f"User ID: {user.telegram_id}\n"
        f"Total Referred: {total_referred}\n"
        f"Referral Bonus: {referral_bonus} USD\n"
        f"Withdrawn: {total_withdrawn:.2f} USD\n\n"
        f"Points Amount: {withdrawal_request.amount} points\n"
        f"USD Equivalent: ${withdrawal_request.usd_equivalent:.2f}\n"
        f"TON Equivalent: {withdrawal_request.ton_equivalent:.4f} TON\n"
        f"Wallet: {withdrawal_request.account_details}\n"
        f"Method: {withdrawal_request.method}\n"
        f"Request ID: #{withdrawal_request.id}\n\n"
        f"Status: {new_status}"
    )

    send_telegram_api("editMessageText", json_payload={
        "chat_id": chat_id,
        "message_id": message_id,
        "text": updated_message_text,
        "reply_markup": json.dumps({})
    })

    send_telegram_api("answerCallbackQuery", json_payload={
        "callback_query_id": callback_query['id'],
        "text": f"Withdrawal request has been {new_status.lower()}."
    })

def send_withdrawal_request_to_admin(withdrawal_request):
    print(f"Attempting to send withdrawal request to admin for request ID: {withdrawal_request.id}")
    system_settings = SystemSettings.objects.first()
    if not system_settings:
        print("SystemSettings not found. Cannot send admin notification.")
        return
    if not system_settings.admin_ids:
        print("Admin IDs not configured in SystemSettings. Cannot send admin notification.")
        return

    admin_ids = system_settings.get_admin_id_list()
    print(f"Admin IDs retrieved: {admin_ids}")
    user = withdrawal_request.user
    total_referred = user.referrals.count()
    referral_bonus = Transaction.objects.filter(user=user, transaction_type='referral_bonus').aggregate(total=Sum('amount'))['total'] or 0
    total_withdrawn = WithdrawalRequest.objects.filter(user=user, status='completed').aggregate(total=Sum('amount'))['total'] or 0

    message_text = (
        f"Withdrawal Request\n\n"
        f"User: {user.first_name or user.username}\n"
        f"User ID: {user.telegram_id}\n"
        f"Total Referred: {total_referred}\n"
        f"Referral Bonus: {referral_bonus} USD\n"
        f"Withdrawn: {total_withdrawn} USD\n\n"
        f"Points Amount: {withdrawal_request.amount} points\n"
        f"USD Equivalent: ${withdrawal_request.usd_equivalent:.2f}\n"
        f"TON Equivalent: {withdrawal_request.ton_equivalent:.4f} TON\n"
        f"Wallet: {withdrawal_request.account_details}\n"
        f"Method: {withdrawal_request.method}\n"
        f"Request ID: #{withdrawal_request.id}\n\n"
        f"Awaiting admin approval..."
    )

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ Pay Now", "callback_data": f"confirm_withdrawal_{withdrawal_request.id}"},
                {"text": "❌ Reject", "callback_data": f"reject_withdrawal_{withdrawal_request.id}"}
            ]
        ]
    }

    for admin_id in admin_ids:
        send_telegram_api("sendMessage", json_payload={
            "chat_id": admin_id,
            "text": message_text,
            "reply_markup": json.dumps(keyboard)
        })
