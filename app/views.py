from django.shortcuts import render, redirect
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.conf import settings
from datetime import timedelta, datetime
from django.utils import timezone
from django.db.models import F, Sum
import hmac
import hashlib
import json
from decimal import Decimal
from urllib.parse import parse_qs
import requests
from django.core.files.base import ContentFile
import pytz
from .models import User, SystemSettings, Transaction, TGTask, UserTGTask, WithdrawalRequest
from .bot import handle_update, send_telegram_api, send_withdrawal_request_to_admin

def get_ton_price():
    """Fetches the current price of TON in USD from CoinGecko."""
    try:
        response = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd")
        response.raise_for_status()
        data = response.json()
        ton_price = Decimal(str(data.get('the-open-network', {}).get('usd', 0)))
        return ton_price
    except requests.exceptions.RequestException as e:
        print(f"Error fetching TON price: {e}")
        return Decimal('0.00')

def is_valid_telegram_data(init_data: str, bot_token: str) -> (bool, str, dict | None):
    """
    Validates the data received from the Telegram Web App.
    Returns a tuple: (is_valid, reason, user_data_dict).
    """
    if not init_data:
        return False, "Error: initData is empty. Cannot authenticate.", None

    try:
        parsed_data = parse_qs(init_data)
        data_params = {k: v[0] for k, v in parsed_data.items()}

        received_hash = data_params.pop("hash", None)
        if not received_hash:
            return False, "Error: 'hash' field not found in initData.", None

        data_check_list = []
        for k, v in sorted(data_params.items()):
            data_check_list.append(f"{k}={v}")
        data_check_string = "\n".join(data_check_list)

        secret_key = hmac.new(key="WebAppData".encode(), msg=bot_token.encode(), digestmod=hashlib.sha256).digest()
        calculated_hash = hmac.new(key=secret_key, msg=data_check_string.encode(), digestmod=hashlib.sha256).hexdigest()

        if calculated_hash != received_hash:
            reason = f"Hash mismatch. Received: {received_hash}, Calculated: {calculated_hash}"
            return False, reason, None

        auth_date_timestamp = data_params.get("auth_date")
        if not auth_date_timestamp:
            return False, "Error: 'auth_date' not found in initData.", None
        
        try:
            auth_datetime = datetime.fromtimestamp(int(auth_date_timestamp), tz=pytz.UTC)
            if datetime.now(pytz.UTC) - auth_datetime > timedelta(hours=24):
                return False, "Error: Data is expired (older than 24 hours).", None
        except ValueError:
            return False, "Error: Invalid 'auth_date' timestamp format.", None

        user_data_str = data_params.get("user", "{}")
        user_data = json.loads(user_data_str)
        return True, "Authentication successful.", user_data

    except (ValueError, KeyError, json.JSONDecodeError) as e:
        return False, f"Exception during validation: {e}", None
    except Exception as e:
        return False, f"An unexpected error occurred: {e}", None

def index_view(request):
    authenticated = False
    user_data = None

    print("index_view: Starting authentication process.")

    # First, check if the user is already authenticated via Django session
    if request.user.is_authenticated:
        authenticated = True
        user = request.user
        user_data = {
            'first_name': user.first_name,
            'last_name': user.last_name,
            'username': user.username,
            'balance': user.balance,
            'profile_image_url': user.get_profile_image_url(),
            'referral_link': f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={user.ref_code}"
        }
        print(f"index_view: User already authenticated via session: {user.username}")
    else:
        print("index_view: User not authenticated via session. Attempting Telegram initData authentication.")
        # If not authenticated, try to authenticate via Telegram initData
        init_data_param = request.GET.get('tgWebAppStartParam') or request.META.get('HTTP_X_TELEGRAM_INIT_DATA') or request.GET.get('initData')
        print(f"index_view: Received init_data_param: {init_data_param}")

        init_data = None
        if init_data_param:
            init_data = init_data_param
        else:
            # Reconstruct init_data from query parameters if not found as a single parameter
            query_params = []
            for key, value in request.GET.items():
                if key != 'csrfmiddlewaretoken':
                    query_params.append(f"{key}={value}")
            if query_params:
                init_data = "&".join(query_params)
        print(f"index_view: Final init_data for validation: {init_data}")

        if init_data:
            bot_token = settings.TELEGRAM_BOT_TOKEN
            success, reason, telegram_user_data = is_valid_telegram_data(init_data, bot_token)
            print(f"index_view: initData validation result: success={success}, reason={reason}")

            if success:
                telegram_id = telegram_user_data.get('id')
                username = telegram_user_data.get('username')
                first_name = telegram_user_data.get('first_name')
                last_name = telegram_user_data.get('last_name')
                photo_url = telegram_user_data.get('photo_url')
                print(f"index_view: Telegram user data: id={telegram_id}, username={username}")

                user, created = User.objects.get_or_create(
                    telegram_id=str(telegram_id),
                    defaults={'username': username, 'first_name': first_name, 'last_name': last_name}
                )
                print(f"index_view: User {'created' if created else 'retrieved'}: {user.username}")

                if photo_url and not user.profile_image:
                    try:
                        response = requests.get(photo_url)
                        if response.status_code == 200:
                            user.profile_image.save(f"{telegram_id}.jpg", ContentFile(response.content), save=True)
                            print(f"index_view: Profile picture saved for {user.username}")
                    except Exception as e:
                        print(f"index_view: Could not fetch profile photo: {e}")
                elif not photo_url:
                    print("index_view: No photo_url found in initData")

                if user.is_suspended:
                    print(f"index_view: User {user.username} is suspended. Redirecting.")
                    return redirect('suspended_view')

                if not created:
                    user.username = username
                    user.first_name = first_name
                    user.last_name = last_name
                    user.save()
                    print(f"index_view: User {user.username} updated.")

                login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                authenticated = True
                user_data = {
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'username': user.username,
                    'balance': user.balance,
                    'profile_image_url': user.get_profile_image_url(),
                    'referral_link': f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={user.ref_code}"
                }
                print(f"index_view: User {user.username} logged in successfully.")
            else:
                print(f"index_view: Telegram data validation failed: {reason}")
                # If validation fails, authenticated remains False, and frontend shows error.
        else:
            print("index_view: No initData found for authentication.")
    
    system_settings = SystemSettings.objects.first()
    point_rate_usd = float(system_settings.point_rate_usd) if system_settings else 0.01 # Default to 0.01 if no settings

    context = {
        'authenticated': authenticated,
        'user_data': user_data,
        'point_rate_usd': point_rate_usd,
    }
    print(f"index_view: Rendering index.html with context: {context}")
    return render(request, 'index.html', context)

@login_required
@csrf_exempt
def get_user_data(request):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'User not authenticated.'}, status=401)
    
    user = request.user
    system_settings = SystemSettings.objects.first()
    
    total_withdrawals = abs(Transaction.objects.filter(user=user, transaction_type='withdrawal').aggregate(Sum('amount'))['amount__sum'] or 0)
    total_tasks = UserTGTask.objects.filter(user=user, status=True).count()
    total_referrals = User.objects.filter(referrer=user).count()
    point_rate_usd = float(system_settings.point_rate_usd) if system_settings else 0.01

    return JsonResponse({
        'status': 'success',
        'user': {
            'first_name': user.first_name,
            'last_name': user.last_name,
            'username': user.username,
            'balance': float(user.balance), # Ensure balance is float for JSON
            'profile_image_url': user.get_profile_image_url(),
            'ton_address': user.ton_address, # Include TON address
            'referral_link': f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={user.ref_code}"
        },
        'stats': {
            'total_withdrawals': float(total_withdrawals),
            'total_tasks': total_tasks,
            'total_referrals': total_referrals,
        },
        'point_rate_usd': point_rate_usd,
    })

@csrf_exempt
def get_tasks(request):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'User not authenticated.'}, status=401)
    user = request.user
    all_tasks = TGTask.objects.filter(status='active')
    completed_task_ids = UserTGTask.objects.filter(user=user, status=True).values_list('task_id', flat=True)

    tasks_data = []
    for task in all_tasks:
        tasks_data.append({
            'id': task.id,
            'title': task.title,
            'task_type': task.task_type,
            'task_url': task.task_url,
            'task_username': task.task_username,
            'reward': task.reward,
            'is_completed': task.id in completed_task_ids,
        })
    return JsonResponse({'status': 'success', 'tasks': tasks_data})

@csrf_exempt
def get_referrals(request):
    user = request.user
    bot_username = settings.TELEGRAM_BOT_USERNAME
    referral_link = f"https://t.me/{bot_username}?start={user.ref_code}"
    referrals = User.objects.filter(referrer=user)
    system_settings = SystemSettings.objects.first()
    referral_earnings = Transaction.objects.filter(user=user, transaction_type='referral_bonus').aggregate(Sum('amount'))['amount__sum'] or 0

    referral_data = []
    for ref in referrals:
        # Calculate total commission earned from this specific referred user
        total_commission_from_ref = Decimal(0)
        if system_settings and system_settings.referral_commission > 0:
            # Find all tasks completed by this referred user
            tasks_completed_by_ref = UserTGTask.objects.filter(user=ref, status=True)
            for user_task in tasks_completed_by_ref:
                task_reward = user_task.task.reward
                commission_percentage = system_settings.referral_commission
                commission_amount = (task_reward * commission_percentage) / 100
                total_commission_from_ref += commission_amount

        referral_data.append({
            'username': ref.username or ref.first_name,
            'joined_at': ref.created_at.strftime("%Y-%m-%d"),
            'commission_earned': total_commission_from_ref, # Add individual commission
        })

    return JsonResponse({
        'status': 'success',
        'referral_link': referral_link,
        'referrals': referral_data,
        'referral_commission': system_settings.referral_commission if system_settings else 0,
        'referral_earnings': referral_earnings,
    })

@csrf_exempt
def telegram_login(request):
    if request.method == 'POST':
        init_data = request.POST.get('initData')
        if not init_data:
            return JsonResponse({'status': 'error', 'message': 'initData not provided'}, status=400)

        bot_token = settings.TELEGRAM_BOT_TOKEN
        success, reason, user_data = is_valid_telegram_data(init_data, bot_token)

        if success:
            telegram_id = user_data.get('id')
            username = user_data.get('username')
            first_name = user_data.get('first_name')
            last_name = user_data.get('last_name')
            photo_url = user_data.get('photo_url')

            user, created = User.objects.get_or_create(
                telegram_id=str(telegram_id),
                defaults={'username': username, 'first_name': first_name, 'last_name': last_name}
            )

            if photo_url and not user.profile_image:
                try:
                    response = requests.get(photo_url)
                    if response.status_code == 200:
                        user.profile_image.save(f"{telegram_id}.jpg", ContentFile(response.content), save=True)
                except Exception as e:
                    print(f"Could not fetch profile photo: {e}")
            elif not photo_url:
                print("No photo_url found in initData")

            if user.is_suspended:
                return JsonResponse({'status': 'suspended'})

            if not created:
                user.username = username
                user.first_name = first_name
                user.last_name = last_name
                user.save()

            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            
            # Return user data and stats for the frontend
            system_settings = SystemSettings.objects.first()
            total_withdrawals = abs(Transaction.objects.filter(user=user, transaction_type='withdrawal').aggregate(Sum('amount'))['amount__sum'] or 0)
            total_tasks = UserTGTask.objects.filter(user=user, status=True).count()
            total_referrals = User.objects.filter(referrer=user).count()

            return JsonResponse({
                'status': 'success',
                'message': 'Login successful',
                'user': {
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'username': user.username,
                    'balance': user.balance,
                    'profile_image_url': user.get_profile_image_url(),
                },
                'stats': {
                    'total_withdrawals': total_withdrawals,
                    'total_tasks': total_tasks,
                    'total_referrals': total_referrals,
                }
            })
        else:
            return JsonResponse({'status': 'error', 'message': f'Invalid Telegram data: {reason}'}, status=403)
    
    return JsonResponse({'status': 'error', 'message': 'Invalid request method'}, status=405)

@login_required
@csrf_exempt
def request_withdrawal(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            address = data.get('address')
            network = data.get('network')
            points_amount = Decimal(data.get('amount')) # This is now points

            user = request.user
            system_settings = SystemSettings.objects.first()

            if not system_settings:
                return JsonResponse({'status': 'error', 'message': 'System settings not configured.'})
            
            if not address:
                return JsonResponse({'status': 'error', 'message': 'Withdrawal address cannot be empty.'})
            if not network:
                return JsonResponse({'status': 'error', 'message': 'Withdrawal method (network) cannot be empty.'})

            # Calculate USD equivalent
            usd_amount = points_amount * system_settings.point_rate_usd

            # Fetch live TON price
            ton_price_usd = get_ton_price()
            if ton_price_usd == Decimal('0.00'):
                return JsonResponse({'status': 'error', 'message': 'Could not fetch live TON price. Please try again later.'})

            # Convert USD to TON
            ton_amount = usd_amount / ton_price_usd if ton_price_usd > 0 else Decimal('0.00')

            if points_amount < system_settings.min_withdrawal_amount:
                return JsonResponse({'status': 'error', 'message': f'Minimum withdrawal is {system_settings.min_withdrawal_amount} points.'})
            if points_amount > system_settings.max_withdrawal_amount:
                return JsonResponse({'status': 'error', 'message': f'Maximum withdrawal is {system_settings.max_withdrawal_amount} points.'})
            if user.balance < points_amount:
                return JsonResponse({'status': 'error', 'message': 'Insufficient balance.'})

            # Deduct points from user balance
            user.balance -= points_amount
            user.save()

            withdrawal_request = WithdrawalRequest.objects.create(
                user=user,
                amount=points_amount,
                usd_equivalent=usd_amount,
                ton_equivalent=ton_amount, # Store TON equivalent
                method=network, 
                account_details=address,
                status='pending'
            )

            # Create a transaction for the withdrawal
            Transaction.objects.create(
                user=user,
                amount=-points_amount,
                transaction_type='withdrawal'
            )

            send_withdrawal_request_to_admin(withdrawal_request)

            return JsonResponse({'status': 'success', 'message': f'Withdrawal request for {points_amount} points (${usd_amount:.2f} / {ton_amount:.4f} TON) submitted successfully.'})
        except json.JSONDecodeError:
            return JsonResponse({'status': 'error', 'message': 'Invalid JSON.'}, status=400)
        except KeyError as e:
            return JsonResponse({'status': 'error', 'message': f'Missing data: {e}.'}, status=400)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': f'An unexpected error occurred: {e}.'}, status=500)
    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'}, status=405)


def suspended_view(request):
    system_settings = SystemSettings.objects.first()
    return render(request, 'suspended.html', {'settings': system_settings})

@csrf_exempt
def telegram_webhook(request):
    if request.method == 'POST':
        try:
            update_data = json.loads(request.body)
            print(f"Received Telegram webhook update: {update_data}")
            handle_update(update_data)
            return HttpResponse('ok')
        except json.JSONDecodeError as e:
            print(f"Telegram webhook JSONDecodeError: {e} - Raw body: {request.body}")
            return HttpResponse('Invalid JSON', status=400)
        except Exception as e:
            print(f"Telegram webhook unexpected error: {e} - Raw body: {request.body}")
            return HttpResponse('Internal Server Error', status=500)
    else:
        return HttpResponse('This is a webhook for a Telegram bot.')

@login_required
def add_user_task(request):
    if request.method == 'POST':
        user = request.user
        settings = SystemSettings.objects.first()

        if not settings or not settings.user_task_add_enabled: # Assuming user_task_add_enabled exists
            return JsonResponse({'status': 'error', 'message': "Adding new tasks is currently disabled."})

        task_title = request.POST.get('task_title')
        task_type = request.POST.get('task_type')
        task_link = request.POST.get('task_link')
        task_username = request.POST.get('task_username')
        quantity = int(request.POST.get('quantity', 0))

        if not all([task_title, task_type, quantity]):
            return JsonResponse({'status': 'error', 'message': "Please fill all the required fields."})

        if task_type.startswith('telegram') and not task_username:
            return JsonResponse({'status': 'error', 'message': "Telegram username is required for this task type."})
        elif not task_type.startswith('telegram') and not task_link:
            return JsonResponse({'status': 'error', 'message': "Task link is required for this task type."})

        if not (settings.user_task_add_min_limit <= quantity <= settings.user_task_add_max_limit): # Assuming these settings exist
            return JsonResponse({'status': 'error', 'message': f"Quantity must be between {settings.user_task_add_min_limit} and {settings.user_task_add_max_limit}."})

        price_per_1000 = settings.user_task_add_tg_price if task_type.startswith('telegram') else settings.user_task_add_social_price # Assuming these settings exist
        total_cost = (Decimal(quantity) / Decimal(1000)) * price_per_1000

        if user.balance < total_cost:
            return JsonResponse({'status': 'error', 'message': "Insufficient balance to create this task."})

        user.balance -= total_cost # Deduct from main balance
        user.save()

        TGTask.objects.create(
            title=task_title,
            task_type=task_type,
            task_url=task_link,
            task_username=task_username,
            task_limit=quantity,
            reward=settings.user_task_add_reward, # Assuming this setting exists
            created_by=user,
            status='active'
        )

        Transaction.objects.create(
            user=user,
            amount=-total_cost,
            transaction_type='user_task_purchase'
        )

        return JsonResponse({'status': 'success', 'message': "Your task has been created successfully!"})

    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})

@login_required
@csrf_exempt
def verify_tg_task(request, task_id):
    if request.method == 'POST':
        try:
            task = TGTask.objects.get(id=task_id)
        except TGTask.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Task not found.'})

        if task.task_type in ['telegram_channel', 'telegram_group']:
            bot_token = settings.TELEGRAM_BOT_TOKEN
            user_id = request.user.telegram_id
            chat_id = f"@{task.task_username}"

            url = f"https://api.telegram.org/bot{bot_token}/getChatMember"
            params = {'chat_id': chat_id, 'user_id': user_id}
            
            try:
                response = requests.get(url, params=params)
                data = response.json()

                if response.status_code == 200 and data.get('ok'):
                    member_status = data['result']['status']
                    if member_status in ['member', 'administrator', 'creator']:
                        user_tg_task, created = UserTGTask.objects.get_or_create(user=request.user, task=task)
                        if not created and user_tg_task.status:
                            return JsonResponse({'status': 'error', 'message': 'You have already completed this task.'})
                        
                        reward = task.reward
                        request.user.balance = F('balance') + reward
                        request.user.save()
                        request.user.refresh_from_db()
                        
                        Transaction.objects.create(user=request.user, amount=reward, transaction_type='tg_task_reward')
                        give_referral_commission(request.user, reward)

                        user_tg_task.status = True
                        user_tg_task.reward_given = reward
                        user_tg_task.completed_at = timezone.now()
                        user_tg_task.save()

                        return JsonResponse({'status': 'success', 'message': f'Verification successful! You have been rewarded {task.reward}.'})
                    else:
                        return JsonResponse({'status': 'error', 'message': 'You have not joined the channel.'})
                else:
                    return JsonResponse({'status': 'error', 'message': 'Could not verify your status. Please try again.'})
            except requests.exceptions.RequestException as e:
                return JsonResponse({'status': 'error', 'message': f'An error occurred: {e}'})
        else:
            return JsonResponse({'status': 'error', 'message': 'Unknown task type for direct verification.'})

    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})

@login_required
@csrf_exempt
def verify_social_media_task(request, task_id):
    if request.method == 'POST':
        try:
            task = TGTask.objects.get(id=task_id)
        except TGTask.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Task not found.'})

        if task.task_type not in ['youtube', 'facebook', 'instagram', 'twitter', 'other']: # Assuming these are social media types
            return JsonResponse({'status': 'error', 'message': 'This is not a social media task.'})

        user = request.user
        user_tg_task, created = UserTGTask.objects.get_or_create(user=user, task=task)

        if user_tg_task.status:
            return JsonResponse({'status': 'error', 'message': 'You have already completed this task.'})

        reward = task.reward
        user.balance = F('balance') + reward
        user.save()
        user.refresh_from_db()

        Transaction.objects.create(user=user, amount=reward, transaction_type='tg_task_reward')
        give_referral_commission(user, reward)

        user_tg_task.status = True
        user_tg_task.reward_given = reward

    user_tg_task.completed_at = timezone.now()
    user_tg_task.save()


    return JsonResponse({'status': 'success', 'message': f'Verification successful! You have been rewarded {reward}.'})

    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})

def give_referral_commission(user, earned_amount):
    """Gives referral commission to the referrer if available."""
    if user.referrer:
        system_settings = SystemSettings.objects.first()
        if system_settings and system_settings.referral_commission > 0:
            commission_percentage = system_settings.referral_commission
            commission_amount = (earned_amount * commission_percentage) / 100
            
            referrer = user.referrer
            referrer.balance += commission_amount
            referrer.save()

            Transaction.objects.create(
                user=referrer,
                amount=commission_amount,
                transaction_type='referral_bonus'
            )

            try:
                message = f"You've received a referral commission of {commission_amount:.4f} coins from {user.first_name or user.username}."
                send_telegram_api("sendMessage", json_payload={
                    "chat_id": referrer.telegram_id,
                    "text": message
                })
            except Exception as e:
                print(f"Failed to send referral commission notification: {e}")
