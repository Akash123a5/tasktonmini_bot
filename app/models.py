from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
import uuid

# ✅ Custom User Manager
class UserManager(BaseUserManager):
    def create_user(self, telegram_id, username=None, **extra_fields):
        if not telegram_id:
            raise ValueError("Telegram ID is required")
        user = self.model(telegram_id=telegram_id, username=username, **extra_fields)
        user.set_unusable_password()  # password login নেই
        user.save(using=self._db)
        return user

    def create_superuser(self, telegram_id=None, username=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not password:
           raise ValueError("Superuser must have a password")
        user = self.model(telegram_id=telegram_id, username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user



# ✅ Custom User Model
class User(AbstractBaseUser, PermissionsMixin):
    telegram_id = models.CharField(max_length=50, unique=True)
    username = models.CharField(max_length=150, unique=True, blank=True, null=True)
    first_name = models.CharField(max_length=100, blank=True, null=True)
    last_name = models.CharField(max_length=100, blank=True, null=True)

    # Profile Picture
    profile_picture = models.ImageField(upload_to='profile_pictures', blank=True, null=True)

    # Referral
    ref_code = models.CharField(max_length=10, unique=True, blank=True)
    referrer = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="referrals"
    )

    # Balance
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)

    #wallet address
    ton_address = models.CharField(max_length=455, blank=True, null=True)  



    # Permissions
    is_active = models.BooleanField(default=True)
    is_suspended = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)


    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)

    # Profile Image
    profile_image = models.ImageField(upload_to='profile_images/', blank=True, null=True)

    objects = UserManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["telegram_id"]


    def save(self, *args, **kwargs):
        if not self.ref_code:
            self.ref_code = uuid.uuid4().hex[:8]  # unique referral code
        super().save(*args, **kwargs)

    def get_profile_image_url(self):
        if self.profile_image:
            return self.profile_image.url
        # Return a default placeholder image if no profile image is set
        return "https://www.pngitem.com/pimgs/m/146-1468479_my-profile-icon-blank-profile-picture-circle-hd.png"

    def __str__(self):
        return f"{self.username or self.telegram_id}"
    


# ✅ Transaction Model (ব্যালেন্স ট্র্যাকিং)
class Transaction(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="transactions")
    amount = models.DecimalField(max_digits=20, decimal_places=10)
    created_at = models.DateTimeField(auto_now_add=True)
    tx_hash = models.CharField(max_length=255, null=True, blank=True, unique=True)

    TRANSACTION_TYPE_CHOICES = [
        ("referral_bonus", "Referral Bonus"),
        ("withdrawal", "Withdrawal"),
        ("tg_task_reward", "TG Task Reward"),

    ]

    transaction_type = models.CharField(max_length=30, choices=TRANSACTION_TYPE_CHOICES)


    def __str__(self):
        return f"{self.user} - {self.amount} ({self.transaction_type})"



# ✅ Withdrawal Request
class WithdrawalRequest(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("completed", "Completed"),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=20, decimal_places=10) # This is now points
    usd_equivalent = models.DecimalField(max_digits=20, decimal_places=10, default=0.00) # New field for USD equivalent
    ton_equivalent = models.DecimalField(max_digits=20, decimal_places=10, default=0.00) # New field for TON equivalent
    method = models.CharField(max_length=50)  # e.g., 'Ton'
    account_details = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    track_id = models.CharField(max_length=255, blank=True, null=True)

    @property
    def status_color(self):
        if self.status == 'pending':
            return 'yellow'
        elif self.status == 'approved':
            return 'green'
        elif self.status == 'rejected':
            return 'red'
        return 'gray'

    def __str__(self):
        return f"{self.user} - {self.amount} ({self.status})"
    



#TG Tasks Model
class TGTask(models.Model):
    STATUS_CHOICES = [
        ("active", "Active"),
        ("inactive", "Inactive"),
        ("processing", "Processing"),
        ("completed", "Completed"),
    ]
    TASK_TYOP_CHOICES = [
        ("telegram_channel", "Telegram Channel"),
        ("telegram_group", "Telegram Group"),
        ("youtube", "YouTube"),
        ("facebook", "Facebook"),
        ("instagram", "Instagram"),
        ("twitter", "Twitter"),
        ("other", "Other"),
    ]
    title = models.CharField(max_length=200)
    task_type = models.CharField(max_length=50, choices=TASK_TYOP_CHOICES, default="other")
    task_username = models.CharField(max_length=100, blank=True, null=True)  # Username of the channel or user
    task_url = models.URLField(max_length=200, blank=True, null=True)  # URL of the task
    task_limit = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    task_data = models.JSONField(blank=True, null=True)  # Additional data related to
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="processing")
    reward = models.DecimalField(max_digits=10, decimal_places=2, default=0
    )
    joined_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='created_tasks')
    def __str__(self):
        return self.title
    
# ✅ User TG Task Model
class UserTGTask(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    task = models.ForeignKey(TGTask, on_delete=models.CASCADE)
    status = models.BooleanField(default=False)  # Task completion status
    completed_at = models.DateTimeField(auto_now_add=True)
    reward_given = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    class Meta:
        unique_together = ("user", "task")  

    def __str__(self):
        return f"{self.user} - {self.task} ({self.completed_at})"
    


# ✅ System Settings Model
    
class SystemSettings(models.Model):
    referral_commission = models.DecimalField(max_digits=5, decimal_places=2, default=10.0)  # %
    min_withdrawal_amount = models.DecimalField(max_digits=10, decimal_places=4, default=1.00)
    max_withdrawal_amount = models.DecimalField(max_digits=10, decimal_places=4, default=100.00)

    point_rate_usd = models.DecimalField(max_digits=20, decimal_places=10, default=0.01)  # 1 point = $0.01





    # Comma separated admin IDs
    admin_ids = models.CharField(max_length=255, blank=True, null=True)


    # Minimum gap between two tasks
    task_time_difference = models.PositiveIntegerField(default=5)

    # Auto Withdraw on/off
    auto_withdraw = models.BooleanField(default=False)

    payout_api_key = models.CharField(max_length=255, blank=True, null=True)


  


    def get_daily_bonus_list(self):
        """Return daily bonus as list of integers"""
        return [int(x) for x in self.daily_bonus.split(",") if x.strip().isdigit()]

    def get_admin_id_list(self):
        """Return admin IDs as list of integers"""
        if not self.admin_ids:
            return []
        return [int(x) for x in self.admin_ids.split(",") if x.strip().isdigit()]


    def __str__(self):
        return "System Settings"
