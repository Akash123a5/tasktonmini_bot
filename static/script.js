// TaskTon App JavaScript
document.addEventListener('DOMContentLoaded', function() {
    const homeBtn = document.getElementById('homeBtn');
    const teamBtn = document.getElementById('teamBtn');
    const contentArea = document.getElementById('contentArea');
    const withdrawBtn = document.getElementById('withdrawBtn');
    const withdrawalModal = document.getElementById('withdrawalModal');
    const closeModal = document.getElementById('closeModal');
    // const postBtn = document.getElementById('postBtn'); // Removed as per user request
    const postModal = document.getElementById('postModal');
    const closePostModal = document.getElementById('closePostModal');
    const profileImage = document.getElementById('profileImage');
    const userName = document.getElementById('userName');
    const userBalance = document.getElementById('userBalance');
    const userBalanceUsd = document.getElementById('userBalanceUsd'); // Changed from userBalanceTon
    const modalBalance = document.getElementById('modalBalance');
    const modalBalanceUsd = document.getElementById('modalBalanceUsd');
    const withdrawAmountInput = document.getElementById('withdrawAmount');
    const calculatedUsdAmountSpan = document.getElementById('calculatedUsdAmount');
    const confirmWithdrawBtn = document.getElementById('confirmWithdrawBtn');

    const taskListContainer = document.getElementById('taskList');
    const taskItemTemplate = document.getElementById('taskItemTemplate');
    const teamPageTemplate = document.getElementById('teamPageTemplate');
    const referralItemTemplate = document.getElementById('referralItemTemplate');

    const homeIcon = document.querySelector('.nav-icon-home');
    const homeText = document.querySelector('.nav-text-home');
    const teamIcon = document.querySelector('.nav-icon-team');
    const teamText = document.querySelector('.nav-text-team');

    let pointRateUsd = 0.01; // Default, will be updated from backend context
    let currentUserBalance = 0; // To store the user's current balance in points

    // --- API Calls ---
    async function fetchData(url, method = 'GET', body = null) {
        const options = {
            method: method,
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken') // Get CSRF token for POST requests
            },
        };
        if (body) {
            options.body = JSON.stringify(body);
        }

        try {
            const response = await fetch(url, options);
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
            }
            return await response.json();
        } catch (error) {
            console.error('Fetch error:', error);
            showNotification(`Error: ${error.message}`, 'error');
            return null;
        }
    }

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    async function loadInitialAppData() {
        console.log("Attempting to load initial app data...");
        const data = await fetchData('/get_user_data/');
        if (data && data.status === 'success') {
            console.log("User data loaded:", data.user);
            updateUserData(data.user, data.stats, data.point_rate_usd); // Pass point_rate_usd
            console.log("Calling loadTasks from loadInitialAppData.");
            await loadTasks();
        } else {
            console.error("Failed to load initial app data. User not authenticated or API error.");
            showNotification("Failed to load initial app data. Please restart the app.", 'error');
        }
    }

    function updateUserData(user, stats, newPointRateUsd) {
        console.log("Updating user data:", user);
        profileImage.src = user.profile_image_url;
        userName.textContent = `Hi, ${user.first_name || user.username}`;
        userBalance.textContent = parseFloat(user.balance).toFixed(2);
        currentUserBalance = parseFloat(user.balance); // Store current balance in points

        pointRateUsd = newPointRateUsd !== undefined ? newPointRateUsd : pointRateUsd; // Update point rate
        const userBalanceInUsd = (currentUserBalance * pointRateUsd).toFixed(2);
        
        userBalanceUsd.textContent = `≈$${userBalanceInUsd}`;
        modalBalance.textContent = parseFloat(user.balance).toFixed(2);
        modalBalanceUsd.textContent = `≈$${userBalanceInUsd}`;
    }

    function truncateAddress(address) {
        if (!address) return '';
        return `${address.substring(0, 4)}...${address.slice(-4)}`;
    }

    async function loadTasks() {
        console.log("Attempting to load tasks...");
        const data = await fetchData('/get_tasks/');
        if (data && data.status === 'success') {
            console.log("Tasks loaded:", data.tasks);
            renderTasks(data.tasks);
        } else {
            console.error("Failed to load tasks. User not authenticated or API error.");
        }
    }

    function renderTasks(tasks) {
        console.log("Rendering tasks. Total tasks:", tasks.length);
        const currentTaskListContainer = document.getElementById('taskList'); // Re-select after content update
        if (!currentTaskListContainer) {
            console.error("Task list container not found for rendering tasks.");
            return;
        } // Added missing closing brace
        currentTaskListContainer.innerHTML = ''; // Clear existing tasks
        if (tasks.length === 0) {
            currentTaskListContainer.innerHTML = '<p class="text-center text-gray-500">No tasks available.</p>';
            return;
        }

        tasks.forEach(task => {
            console.log("Rendering task:", task.title);
            const clone = taskItemTemplate.content.cloneNode(true);
            clone.querySelector('.task-title').textContent = task.title;
            clone.querySelector('.task-type-label').textContent = formatTaskType(task.task_type);
            
            const taskItemDiv = clone.querySelector('.task-item');
            taskItemDiv.dataset.taskId = task.id;
            taskItemDiv.dataset.taskType = task.task_type;
            taskItemDiv.dataset.taskUrl = task.task_url;
            taskItemDiv.dataset.taskUsername = task.task_username;

            const taskRewardSpan = clone.querySelector('.task-reward');
            const taskPointsDisplay = clone.querySelector('.task-points-display');
            const taskClaimButton = clone.querySelector('.task-claim-button');

            taskRewardSpan.textContent = task.reward;
            taskClaimButton.dataset.taskId = task.id;
            taskClaimButton.dataset.taskType = task.task_type;

            if (task.is_completed) {
                taskItemDiv.classList.add('opacity-50', 'pointer-events-none');
                taskPointsDisplay.innerHTML = `
                    <span class="bg-green-100 text-green-700 px-3 py-1 rounded-lg text-sm font-semibold">Completed</span>
                `;
                taskClaimButton.remove(); // Remove the claim button if completed
            } else {
                taskClaimButton.classList.add('hidden'); // Initially hide the claim button
            }

            const taskIconBg = clone.querySelector('.task-icon-bg');
            if (task.task_type.includes('telegram')) {
                taskIconBg.classList.add('bg-blue-500');
            } else if (task.task_type === 'youtube') {
                taskIconBg.classList.add('bg-red-500');
            } else if (task.task_type === 'twitter') {
                taskIconBg.classList.add('bg-blue-400');
            } else {
                taskIconBg.classList.add('bg-gray-700');
            }

            currentTaskListContainer.appendChild(clone);
        });
        attachTaskActionHandlers(); // Attach handlers for points display and claim buttons
        // addPostButtonHandler(); // Removed as per user request
    }

    function attachTaskActionHandlers() {
        document.querySelectorAll('.task-item').forEach(taskItemDiv => {
            const taskPointsDisplay = taskItemDiv.querySelector('.task-points-display');
            const taskClaimButton = taskItemDiv.querySelector('.task-claim-button');
            const taskId = taskItemDiv.dataset.taskId;
            const taskType = taskItemDiv.dataset.taskType;
            const taskUrl = taskItemDiv.dataset.taskUrl;
            const taskUsername = taskItemDiv.dataset.taskUsername;

            if (taskPointsDisplay && taskClaimButton) {
                taskPointsDisplay.addEventListener('click', function(e) {
                    e.stopPropagation();
                    taskPointsDisplay.classList.add('hidden'); // Hide points display
                    taskClaimButton.classList.remove('hidden'); // Show claim button

                    // Perform navigation when points display is clicked
                    // Add a small delay to ensure UI updates before navigation
                    setTimeout(() => {
                        if (taskType === 'telegram_channel' || taskType === 'telegram_group') {
                            if (taskUsername) {
                                window.Telegram?.WebApp?.openLink(`https://t.me/${taskUsername}`);
                            } else {
                                showNotification('Telegram username not available for this task.', 'error');
                            }
                        } else if (taskUrl) {
                            window.Telegram?.WebApp?.openLink(taskUrl);
                        } else {
                            showNotification('Task link not available.', 'error');
                        }
                    }, 100); // 100ms delay
                });

                taskClaimButton.addEventListener('click', async function(e) {
                    e.stopPropagation();
                    this.disabled = true;
                    this.textContent = 'Processing...';
                    this.classList.add('opacity-70');

                    // No navigation here, as it's handled by the points display click

                    let verificationResult;
                    if (taskType !== 'telegram_channel' && taskType !== 'telegram_group') {
                        showNotification('Please complete the task and wait for verification.', 'info');
                        await new Promise(resolve => setTimeout(resolve, 5000)); // 5 seconds delay
                        verificationResult = await fetchData(`/verify_social_media_task/${taskId}/`, 'POST', {});
                    } else {
                        verificationResult = await fetchData(`/verify_tg_task/${taskId}/`, 'POST', {});
                    }

                    if (verificationResult && verificationResult.status === 'success') {
                        showNotification(verificationResult.message, 'success');
                        const rewardContainer = taskItemDiv.querySelector('.relative'); // Get the parent of points/claim buttons
                        if (rewardContainer) {
                            rewardContainer.innerHTML = `
                                <span class="bg-green-100 text-green-700 px-3 py-1 rounded-lg text-sm font-semibold">Completed</span>
                            `;
                        }
                        taskItemDiv.classList.add('opacity-50', 'pointer-events-none');
                        loadInitialAppData(); // Refresh user data and tasks
                    } else if (verificationResult) {
                        showNotification(verificationResult.message, 'error');
                        this.disabled = false;
                        this.textContent = 'Claim';
                        this.classList.remove('opacity-70');
                    } else {
                        this.disabled = false;
                        this.textContent = 'Claim';
                        this.classList.remove('opacity-70');
                    }
                });
            }
        });
    }

    function formatTaskType(type) {
        return type.replace(/_/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
    }

    async function loadReferrals() {
        const data = await fetchData('/get_referrals/');
        if (data && data.status === 'success') {
            renderReferrals(data.referral_link, data.referrals, data.referral_commission, data.referral_earnings);
        }
    }

    function renderReferrals(link, referrals, commission, earnings) {
        contentArea.innerHTML = ''; // Clear current content
        const clone = teamPageTemplate.content.cloneNode(true);

        clone.getElementById('totalReferrals').textContent = referrals.length;
        clone.getElementById('referralCommission').textContent = commission;
        clone.getElementById('referralEarnings').textContent = parseFloat(earnings).toFixed(2) + '$'; // Always display in USD

        const referralListDiv = clone.getElementById('referralList');
        referralListDiv.innerHTML = ''; // Clear existing list

        const referralLevelsInfo = clone.getElementById('referralLevelsInfo');
        const lv2ReferralCard = clone.getElementById('lv2ReferralCard');

        if (referrals.length === 0) {
            referralListDiv.innerHTML = '<p class="text-center text-gray-500">No referrals yet.</p>';
            if (referralLevelsInfo) referralLevelsInfo.classList.remove('hidden');
            if (lv2ReferralCard) lv2ReferralCard.classList.remove('hidden');
        } else {
            if (referralLevelsInfo) referralLevelsInfo.classList.add('hidden');
            if (lv2ReferralCard) lv2ReferralCard.classList.add('hidden');

            referrals.forEach(ref => {
                const refClone = referralItemTemplate.content.cloneNode(true);
                const username = ref.username || 'Unknown User';
                refClone.querySelector('.referral-username').textContent = username;
                refClone.querySelector('.referral-joined-at').textContent = `Joined: ${new Date(ref.joined_at).toLocaleDateString()}`;
                
                const commissionEarned = parseFloat(ref.commission_earned);
                if (!isNaN(commissionEarned)) {
                    refClone.querySelector('.referral-commission').textContent = `+${commissionEarned.toFixed(2)}`;
                } else {
                    refClone.querySelector('.referral-commission').textContent = `+0.00`; // Default to 0 if NaN
                }
                
                refClone.querySelector('.referral-initials').textContent = username.substring(0, 2).toUpperCase();
                referralListDiv.appendChild(refClone);
            });
        }
        
        contentArea.appendChild(clone);
        addInviteButtonHandler(link); // Pass the referral link
    }

    // --- Navigation Functions ---
    function switchToHome() {
        console.log("Switching to Home view.");
        homeIcon.className = 'w-8 h-8 bg-black rounded-lg flex items-center justify-center mb-1 nav-icon-home';
        homeText.className = 'text-black text-sm font-semibold nav-text-home';
        
        teamIcon.className = 'w-8 h-8 flex items-center justify-center mb-1 nav-icon-team';
        teamIcon.querySelector('svg').style.color = '#9ca3af';
        teamText.className = 'text-gray-400 text-sm nav-text-team';
        
        contentArea.style.opacity = '0';
        setTimeout(async () => {
            console.log("Home view: Re-rendering content area.");
            // Re-add the bounty task header and task list container
            contentArea.innerHTML = `
                <div class="flex items-center justify-between mb-4">
                    <h3 class="text-xl font-bold text-gray-800">Bounty Task</h3>
                </div>
                <div class="space-y-3" id="taskList">
                    <!-- Dynamic tasks will be loaded here by JavaScript -->
                </div>
            `;
            // Re-select taskListContainer after contentArea.innerHTML is updated
            const updatedTaskListContainer = document.getElementById('taskList');
            if (updatedTaskListContainer) {
                await loadTasks(); // Load tasks dynamically
            } else {
                console.error("Updated task list container not found after re-rendering content area.");
            }
            contentArea.style.opacity = '1';
        }, 150);
    }
    
    function switchToTeam() {
        teamIcon.className = 'w-8 h-8 bg-black rounded-lg flex items-center justify-center mb-1 nav-icon-team active';
        teamIcon.querySelector('svg').style.color = 'white';
        teamText.className = 'text-black text-sm font-semibold nav-text-team active';
        
        homeIcon.className = 'w-8 h-8 flex items-center justify-center mb-1 nav-icon-home inactive';
        homeIcon.querySelector('svg').style.color = '#9ca3af';
        homeText.className = 'text-gray-400 text-sm nav-text-home inactive';
        
        contentArea.style.opacity = '0';
        setTimeout(async () => {
            await loadReferrals(); // Load referrals dynamically
            contentArea.style.opacity = '1';
        }, 150);
    }
    
    function addClaimButtonHandlers() {
        const claimButtons = document.querySelectorAll('.claim-button');
        claimButtons.forEach(button => {
            button.addEventListener('click', async function(e) {
                e.stopPropagation(); // Prevent the parent task item's click handler from firing
                const taskId = this.dataset.taskId;
                const taskType = this.dataset.taskType;
                const taskItemDiv = this.closest('.task-item'); // Get the parent task item

                this.disabled = true;
                this.textContent = 'Processing...';
                this.classList.add('opacity-70');

                // Open task link if available (from the parent task item's dataset)
                const taskUrl = taskItemDiv.dataset.taskUrl;
                const taskUsername = taskItemDiv.dataset.taskUsername;
                if (taskUrl) {
                    window.Telegram?.WebApp?.openLink(taskUrl);
                } else if (taskUsername) {
                    window.Telegram?.WebApp?.openLink(`https://t.me/${taskUsername}`);
                }

                let verificationResult;
                if (taskType !== 'telegram_channel' && taskType !== 'telegram_group') {
                    showNotification('Please complete the task and wait for verification.', 'info');
                    // Simulate a delay for social media tasks before allowing verification
                    await new Promise(resolve => setTimeout(resolve, 5000)); // 5 seconds delay
                    verificationResult = await fetchData(`/verify_social_media_task/${taskId}/`, 'POST', {});
                } else {
                    // Direct verification for Telegram tasks
                    verificationResult = await fetchData(`/verify_tg_task/${taskId}/`, 'POST', {});
                }

                if (verificationResult && verificationResult.status === 'success') {
                    showNotification(verificationResult.message, 'success');
                    // Replace claim button with Completed status
                    const rewardContainer = this.closest('.flex.items-center.justify-center');
                    if (rewardContainer) {
                        rewardContainer.innerHTML = `
                            <span class="bg-green-100 text-green-700 px-3 py-1 rounded-lg text-sm font-semibold">Completed</span>
                        `;
                    }
                    taskItemDiv.classList.add('opacity-50', 'pointer-events-none');
                    loadInitialAppData(); // Refresh user data and tasks
                } else if (verificationResult) {
                    showNotification(verificationResult.message, 'error');
                    this.disabled = false;
                    this.textContent = 'Claim';
                    this.classList.remove('opacity-70');
                } else {
                    this.disabled = false;
                    this.textContent = 'Claim';
                    this.classList.remove('opacity-70');
                }
            });
        });
    }
    
    function addInviteButtonHandler(referralLink) {
        const inviteBtn = document.getElementById('inviteMembersBtn');
        // const referralLinkDisplay = document.getElementById('referralLinkDisplay'); // No longer needed

        if (inviteBtn) {
            inviteBtn.addEventListener('click', function() {
                console.log("Invite Members button clicked.");
                const referralLinkInput = document.getElementById('referralLinkInput');
                const currentReferralLink = referralLinkInput ? referralLinkInput.value : null;
                console.log("Referral Link from input:", currentReferralLink);
                console.log("Telegram WebApp object:", window.Telegram?.WebApp);

                if (currentReferralLink && window.Telegram && window.Telegram.WebApp) {
                    const messageText = `TO DO NOW!⭐ Start your online work journey and earn extra income.`;
                    
                    if (typeof Telegram.WebApp.shareUrl === 'function') {
                        console.log("Using Telegram.WebApp.shareUrl to share URL:", currentReferralLink, "with message:", messageText);
                        Telegram.WebApp.shareUrl(currentReferralLink, messageText);
                        showNotification('Referral link shared to Telegram!', 'success');
                    } else {
                        // Fallback to openLink if shareUrl is not available
                        const encodedUrl = encodeURIComponent(currentReferralLink);
                        const encodedText = encodeURIComponent(messageText);
                        const telegramShareUrl = `https://t.me/share/url?url=${encodedUrl}&text=${encodedText}`;
                        
                        console.log("Telegram.WebApp.shareUrl not found, falling back to openLink:", telegramShareUrl);
                        Telegram.WebApp.openLink(telegramShareUrl);
                        showNotification('Referral link opened in Telegram for sharing!', 'success');
                    }
                } else {
                    console.error("Failed to share referral link. Conditions not met.");
                    showNotification('Referral link or Telegram WebApp not available. Please ensure you are in a Telegram WebApp environment and your referral link is set.', 'error');
                }
            });
        }
    }
    
    function openWithdrawalModal() {
        console.log("Opening withdrawal modal.");
        withdrawalModal.classList.remove('hidden');
        document.body.style.overflow = 'hidden';
        // Reset input and calculated amount when opening
        withdrawAmountInput.value = '';
        calculatedUsdAmountSpan.textContent = '$0.00';
    }
    
    function closeWithdrawalModal() {
        console.log("Closing withdrawal modal.");
        withdrawalModal.classList.add('hidden');
        document.body.style.overflow = 'auto';
    }
    
    function openPostModal() {
        console.log("Attempting to open Post modal. Modal element:", postModal);
        if (postModal) {
            postModal.classList.remove('hidden');
            document.body.style.overflow = 'hidden';
            console.log("Post modal opened.");
        } else {
            console.error("Post modal element not found for opening.");
        }
    }
    
    function closePostModalFunc() {
        console.log("Attempting to close Post modal. Modal element:", postModal);
        if (postModal) {
            postModal.classList.add('hidden');
            document.body.style.overflow = 'auto';
            console.log("Post modal closed.");
        } else {
            console.error("Post modal element not found for closing.");
        }
    }
    
    function showNotification(message, type = 'success') {
        const notification = document.createElement('div');
        notification.className = `fixed top-4 left-1/2 transform -translate-x-1/2 px-4 py-2 rounded-lg z-50 transition-all duration-300 
                                 ${type === 'success' ? 'bg-green-500 text-white' : 'bg-red-500 text-white'}`;
        notification.textContent = message;
        notification.style.opacity = '0';
        notification.style.transform = 'translateX(-50%) translateY(-20px)';
        
        document.body.appendChild(notification);
        
        setTimeout(() => {
            notification.style.opacity = '1';
            notification.style.transform = 'translateX(-50%) translateY(0)';
        }, 100);
        
        setTimeout(() => {
            notification.style.opacity = '0';
            notification.style.transform = 'translateX(-50%) translateY(-20px)';
            setTimeout(() => {
                document.body.removeChild(notification);
            }, 300);
        }, 2000);
    }
    

    homeBtn.addEventListener('click', function(e) {
        e.preventDefault();
        this.blur();
        console.log("Home button clicked. Switching to Home.");
        switchToHome();
    });

    teamBtn.addEventListener('click', function(e) {
        e.preventDefault();
        this.blur();
        console.log("Team button clicked. Switching to Team.");
        switchToTeam();
    });

    withdrawBtn.addEventListener('click', function(e) {
        e.preventDefault();
        this.blur();
        console.log("Withdraw button clicked. Opening withdrawal modal.");
        openWithdrawalModal();
    });

    closeModal.addEventListener('click', function(e) {
        e.preventDefault();
        this.blur();
        console.log("Close modal button clicked. Closing withdrawal modal.");
        closeWithdrawalModal();
    });

    // New: Event listener for amount input to calculate USD
    withdrawAmountInput.addEventListener('input', function() {
        const points = parseFloat(this.value);
        if (!isNaN(points) && points > 0) {
            const usdEquivalent = (points * pointRateUsd).toFixed(2);
            calculatedUsdAmountSpan.textContent = `$${usdEquivalent}`;
        } else {
            calculatedUsdAmountSpan.textContent = '$0.00';
        }
    });

    // New: Event listener for confirm withdrawal button
    confirmWithdrawBtn.addEventListener('click', async function(e) {
        e.preventDefault();
        this.disabled = true;
        this.textContent = 'Processing...';
        this.classList.add('opacity-70');

        const pointsToWithdraw = parseFloat(withdrawAmountInput.value);
        if (isNaN(pointsToWithdraw) || pointsToWithdraw <= 0) {
            showNotification('Please enter a valid amount of points to withdraw.', 'error');
            this.disabled = false;
            this.textContent = 'Withdraw';
            this.classList.remove('opacity-70');
            return;
        }

        if (pointsToWithdraw > currentUserBalance) {
            showNotification('Insufficient balance.', 'error');
            this.disabled = false;
            this.textContent = 'Withdraw';
            this.classList.remove('opacity-70');
            return;
        }
        const withdrawalAddress = document.getElementById('withdrawAddress').value;
        const withdrawalMethod = document.getElementById('withdrawMethod').value;

        if (!withdrawalAddress) {
            showNotification('Please enter your withdrawal address.', 'error');
            this.disabled = false;
            this.textContent = 'Withdraw';
            this.classList.remove('opacity-70');
            return;
        }

        const withdrawalData = {
            amount: pointsToWithdraw, // Send points to backend
            address: withdrawalAddress,
            network: withdrawalMethod
        };

        const result = await fetchData('/request_withdrawal/', 'POST', withdrawalData);

        if (result && result.status === 'success') {
            showNotification(result.message, 'success');
            closeWithdrawalModal();
            loadInitialAppData(); // Refresh user data and balance
        } else if (result) {
            showNotification(result.message, 'error');
        }
        this.disabled = false;
        this.textContent = 'Withdraw';
        this.classList.remove('opacity-70');
    });

    closePostModal.addEventListener('click', function(e) {
        e.preventDefault();
        this.blur();
        closePostModalFunc();
    });
    
    // Initial load logic
    console.log("isAuthenticated from Django context:", window.isAuthenticated);
    console.log("pointRateUsd from Django context:", pointRateUsd);

    // Always attempt to load initial app data
    loadInitialAppData();
    
    contentArea.style.transition = 'opacity 0.3s ease-in-out';
    
    const allButtons = document.querySelectorAll('button');
    allButtons.forEach(button => {
        button.addEventListener('mousedown', function(e) {
            e.preventDefault();
            this.blur();
        });
        
        button.addEventListener('touchstart', function(e) {
            this.style.transform = 'scale(0.95)';
            this.blur();
        });
        
        button.addEventListener('touchend', function(e) {
            this.style.transform = 'scale(1)';
            this.blur();
        });
        
        button.addEventListener('click', function(e) {
            e.preventDefault();
            this.blur();
            
            const ripple = document.createElement('span');
            const rect = this.getBoundingClientRect();
            const size = Math.max(rect.width, rect.height);
            const x = e.clientX - rect.left - size / 2;
            const y = e.clientY - rect.top - size / 2;
            
            ripple.style.width = ripple.style.height = size + 'px';
            ripple.style.left = x + 'px';
            ripple.style.top = y + 'px';
            ripple.classList.add('ripple');
            
            this.appendChild(ripple);
            
            setTimeout(() => {
                ripple.remove();
            }, 600);
        });
    });
    
    let lastTouchEnd = 0;
    document.addEventListener('touchend', function (event) {
        const now = (new Date()).getTime();
        if (now - lastTouchEnd <= 300) {
            event.preventDefault();
        }
        lastTouchEnd = now;
    }, false);
    
    function handleViewportChange() {
        const vh = window.innerHeight * 0.01;
        document.documentElement.style.setProperty('--vh', `${vh}px`);
    }
    
    window.addEventListener('resize', handleViewportChange);
    handleViewportChange();
    
    const style = document.createElement('style');
    style.textContent = `
        .ripple {
            position: absolute;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.3);
            transform: scale(0);
            animation: ripple-animation 0.6s linear;
            pointer-events: none;
        }
        
        @keyframes ripple-animation {
            to {
                transform: scale(4);
                opacity: 0;
            }
        }
        
        button {
            position: relative;
            overflow: hidden;
        }
    `;
    document.head.appendChild(style);
});
