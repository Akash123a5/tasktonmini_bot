from django.contrib import admin
from .models import TGTask, UserTGTask, SystemSettings, User, Transaction, WithdrawalRequest

# Custom Admin for User Model
class UserAdmin(admin.ModelAdmin):
    list_display = ('telegram_id', 'username', 'first_name', 'last_name', 'balance', 'is_staff', 'is_suspended', 'created_at')
    search_fields = ('telegram_id', 'username', 'first_name', 'last_name', 'ref_code')
    list_filter = ('is_staff', 'is_suspended', 'created_at')
    readonly_fields = ('created_at', 'ref_code')
    fieldsets = (
        (None, {'fields': ('telegram_id', 'username', 'first_name', 'last_name', 'profile_picture', 'ton_address')}),
        ('Referral Information', {'fields': ('ref_code', 'referrer')}),
        ('Financial Information', {'fields': ('balance',)}),
        ('Permissions', {'fields': ('is_active', 'is_suspended', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'created_at')}),
    )

# Custom Admin for Transaction Model
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'transaction_type', 'created_at', 'tx_hash')
    search_fields = ('user__username', 'user__telegram_id', 'tx_hash')
    list_filter = ('transaction_type', 'created_at')
    readonly_fields = ('created_at',)

# Custom Admin for WithdrawalRequest Model
class WithdrawalRequestAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'usd_equivalent', 'ton_equivalent', 'method', 'account_details', 'status', 'created_at')
    search_fields = ('user__username', 'user__telegram_id', 'account_details', 'track_id')
    list_filter = ('status', 'method', 'created_at')
    readonly_fields = ('created_at',)

# Custom Admin for TGTask Model
class TGTaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'task_type', 'task_limit', 'reward', 'joined_count', 'status', 'created_by', 'created_at')
    search_fields = ('title', 'task_username', 'task_url')
    list_filter = ('task_type', 'status', 'created_at')
    readonly_fields = ('created_at', 'joined_count')

# Custom Admin for UserTGTask Model
class UserTGTaskAdmin(admin.ModelAdmin):
    list_display = ('user', 'task', 'status', 'reward_given', 'completed_at')
    search_fields = ('user__username', 'user__telegram_id', 'task__title')
    list_filter = ('status', 'completed_at')
    readonly_fields = ('completed_at',)

# Custom Admin for SystemSettings Model
class SystemSettingsAdmin(admin.ModelAdmin):
    list_display = ('referral_commission', 'min_withdrawal_amount', 'max_withdrawal_amount', 'point_rate_usd', 'auto_withdraw', 'task_time_difference')
    fieldsets = (
        (None, {'fields': ('referral_commission', 'min_withdrawal_amount', 'max_withdrawal_amount', 'point_rate_usd')}),
        ('Admin Settings', {'fields': ('admin_ids', 'payout_api_key')}),
        ('Task Settings', {'fields': ('task_time_difference',)}),
        ('Withdrawal Settings', {'fields': ('auto_withdraw',)}),
    )

# Register your models here
admin.site.register(User, UserAdmin)
admin.site.register(Transaction, TransactionAdmin)
admin.site.register(WithdrawalRequest, WithdrawalRequestAdmin)
admin.site.register(TGTask, TGTaskAdmin)
admin.site.register(UserTGTask, UserTGTaskAdmin)
admin.site.register(SystemSettings, SystemSettingsAdmin)
