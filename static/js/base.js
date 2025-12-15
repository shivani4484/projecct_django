/**
 * Base JavaScript functionality for the Proctored Exam Platform
 */

// Global app object
window.ExamPlatform = {
    config: {
        apiBaseUrl: '/api/v1',
        csrfToken: null,
        currentUser: null
    },
    
    // Initialize the application
    init() {
        this.setupCSRF();
        this.setupGlobalEventListeners();
        this.setupModals();
        this.setupDropdowns();
        this.setupTabs();
        this.setupForms();
        this.setupTooltips();
        console.log('Exam Platform initialized');
    },
    
    // Setup CSRF token for API requests
    setupCSRF() {
        const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]');
        if (csrfToken) {
            this.config.csrfToken = csrfToken.value;
        }
    },
    
    // Setup global event listeners
    setupGlobalEventListeners() {
        // Handle all form submissions with loading states
        document.addEventListener('submit', (e) => {
            const form = e.target;
            if (form.tagName === 'FORM') {
                this.handleFormSubmit(form);
            }
        });
        
        // Handle API buttons
        document.addEventListener('click', (e) => {
            if (e.target.hasAttribute('data-api-action')) {
                e.preventDefault();
                this.handleApiAction(e.target);
            }
        });
        
        // Handle keyboard shortcuts
        document.addEventListener('keydown', (e) => {
            this.handleKeyboardShortcuts(e);
        });
    },
    
    // Handle form submissions with loading states
    handleFormSubmit(form) {
        const submitBtn = form.querySelector('button[type="submit"], input[type="submit"]');
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.classList.add('loading');
            
            // Add spinner if not present
            if (!submitBtn.querySelector('.spinner')) {
                const spinner = document.createElement('span');
                spinner.className = 'spinner';
                submitBtn.insertBefore(spinner, submitBtn.firstChild);
            }
            
            // Re-enable after 5 seconds as fallback
            setTimeout(() => {
                submitBtn.disabled = false;
                submitBtn.classList.remove('loading');
                const spinner = submitBtn.querySelector('.spinner');
                if (spinner) spinner.remove();
            }, 5000);
        }
    },
    
    // Handle API actions
    async handleApiAction(element) {
        const action = element.getAttribute('data-api-action');
        const url = element.getAttribute('data-api-url');
        const method = element.getAttribute('data-api-method') || 'GET';
        const confirm = element.getAttribute('data-confirm');
        
        if (confirm && !window.confirm(confirm)) {
            return;
        }
        
        try {
            element.disabled = true;
            element.classList.add('loading');
            
            const response = await this.apiRequest(url, {
                method: method,
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.config.csrfToken
                }
            });
            
            if (response.ok) {
                this.showMessage('Action completed successfully', 'success');
                
                // Handle redirect
                const redirect = element.getAttribute('data-redirect');
                if (redirect) {
                    window.location.href = redirect;
                }
                
                // Handle reload
                if (element.hasAttribute('data-reload')) {
                    window.location.reload();
                }
            } else {
                throw new Error('Action failed');
            }
        } catch (error) {
            this.showMessage('Action failed: ' + error.message, 'error');
        } finally {
            element.disabled = false;
            element.classList.remove('loading');
        }
    },
    
    // Handle keyboard shortcuts
    handleKeyboardShortcuts(e) {
        // Escape key closes modals
        if (e.key === 'Escape') {
            this.closeAllModals();
        }
        
        // Ctrl/Cmd + Enter submits forms
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
            const activeForm = document.activeElement.closest('form');
            if (activeForm) {
                activeForm.submit();
            }
        }
    },
    
    // API request helper
    async apiRequest(url, options = {}) {
        const defaultOptions = {
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': this.config.csrfToken
            }
        };
        
        const mergedOptions = {
            ...defaultOptions,
            ...options,
            headers: {
                ...defaultOptions.headers,
                ...options.headers
            }
        };
        
        return fetch(url, mergedOptions);
    },
    
    // Show message to user
    showMessage(message, type = 'info', duration = 5000) {
        const alertContainer = document.getElementById('alert-container') || this.createAlertContainer();
        
        const alert = document.createElement('div');
        alert.className = `alert alert-${type}`;
        alert.textContent = message;
        
        // Add close button
        const closeBtn = document.createElement('button');
        closeBtn.innerHTML = '×';
        closeBtn.className = 'alert-close';
        closeBtn.onclick = () => alert.remove();
        alert.appendChild(closeBtn);
        
        alertContainer.appendChild(alert);
        
        // Auto remove after duration
        if (duration > 0) {
            setTimeout(() => {
                if (alert.parentNode) {
                    alert.remove();
                }
            }, duration);
        }
        
        return alert;
    },
    
    // Create alert container if it doesn't exist
    createAlertContainer() {
        const container = document.createElement('div');
        container.id = 'alert-container';
        container.style.cssText = `
            position: fixed;
            top: 1rem;
            right: 1rem;
            z-index: 1050;
            max-width: 400px;
        `;
        document.body.appendChild(container);
        return container;
    },
    
    // Modal functionality
    setupModals() {
        document.addEventListener('click', (e) => {
            if (e.target.hasAttribute('data-modal-target')) {
                e.preventDefault();
                const modalId = e.target.getAttribute('data-modal-target');
                this.openModal(modalId);
            }
            
            if (e.target.hasAttribute('data-modal-close')) {
                e.preventDefault();
                this.closeModal(e.target.closest('.modal-overlay'));
            }
            
            // Close modal when clicking overlay
            if (e.target.classList.contains('modal-overlay')) {
                this.closeModal(e.target);
            }
        });
    },
    
    openModal(modalId) {
        const modal = document.getElementById(modalId);
        if (modal) {
            modal.classList.add('active');
            document.body.style.overflow = 'hidden';
        }
    },
    
    closeModal(modal) {
        if (modal) {
            modal.classList.remove('active');
            document.body.style.overflow = '';
        }
    },
    
    closeAllModals() {
        document.querySelectorAll('.modal-overlay.active').forEach(modal => {
            this.closeModal(modal);
        });
    },
    
    // Dropdown functionality
    setupDropdowns() {
        document.addEventListener('click', (e) => {
            // Toggle dropdown
            if (e.target.closest('.dropdown-toggle')) {
                e.preventDefault();
                const dropdown = e.target.closest('.dropdown');
                dropdown.classList.toggle('active');
                
                // Close other dropdowns
                document.querySelectorAll('.dropdown.active').forEach(d => {
                    if (d !== dropdown) {
                        d.classList.remove('active');
                    }
                });
            }
            
            // Close dropdowns when clicking outside
            if (!e.target.closest('.dropdown')) {
                document.querySelectorAll('.dropdown.active').forEach(d => {
                    d.classList.remove('active');
                });
            }
        });
    },
    
    // Tab functionality
    setupTabs() {
        document.addEventListener('click', (e) => {
            if (e.target.classList.contains('tab-link')) {
                e.preventDefault();
                
                const tabContainer = e.target.closest('.tabs').parentNode;
                const targetId = e.target.getAttribute('href').substring(1);
                
                // Remove active class from all tabs and content
                tabContainer.querySelectorAll('.tab-link').forEach(tab => {
                    tab.classList.remove('active');
                });
                tabContainer.querySelectorAll('.tab-content').forEach(content => {
                    content.classList.remove('active');
                });
                
                // Add active class to clicked tab and corresponding content
                e.target.classList.add('active');
                const targetContent = document.getElementById(targetId);
                if (targetContent) {
                    targetContent.classList.add('active');
                }
            }
        });
    },
    
    // Form enhancements
    setupForms() {
        // Auto-resize textareas
        document.querySelectorAll('textarea[data-auto-resize]').forEach(textarea => {
            textarea.addEventListener('input', () => {
                textarea.style.height = 'auto';
                textarea.style.height = textarea.scrollHeight + 'px';
            });
        });
        
        // Form validation
        document.querySelectorAll('form[data-validate]').forEach(form => {
            form.addEventListener('submit', (e) => {
                if (!this.validateForm(form)) {
                    e.preventDefault();
                }
            });
        });
        
        // Real-time validation
        document.querySelectorAll('input[data-validate], textarea[data-validate]').forEach(field => {
            field.addEventListener('blur', () => {
                this.validateField(field);
            });
        });
    },
    
    // Form validation
    validateForm(form) {
        let isValid = true;
        const fields = form.querySelectorAll('input[required], textarea[required], select[required]');
        
        fields.forEach(field => {
            if (!this.validateField(field)) {
                isValid = false;
            }
        });
        
        return isValid;
    },
    
    validateField(field) {
        const value = field.value.trim();
        let isValid = true;
        let errorMessage = '';
        
        // Required validation
        if (field.hasAttribute('required') && !value) {
            isValid = false;
            errorMessage = 'This field is required';
        }
        
        // Email validation
        if (field.type === 'email' && value) {
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(value)) {
                isValid = false;
                errorMessage = 'Please enter a valid email address';
            }
        }
        
        // Password validation
        if (field.type === 'password' && value) {
            if (value.length < 8) {
                isValid = false;
                errorMessage = 'Password must be at least 8 characters long';
            }
        }
        
        // Update field appearance
        field.classList.toggle('is-invalid', !isValid);
        field.classList.toggle('is-valid', isValid && value);
        
        // Show/hide error message
        let errorElement = field.parentNode.querySelector('.form-error');
        if (!isValid && errorMessage) {
            if (!errorElement) {
                errorElement = document.createElement('div');
                errorElement.className = 'form-error';
                field.parentNode.appendChild(errorElement);
            }
            errorElement.textContent = errorMessage;
        } else if (errorElement) {
            errorElement.remove();
        }
        
        return isValid;
    },
    
    // Tooltip functionality
    setupTooltips() {
        // Simple tooltip implementation
        document.querySelectorAll('[data-tooltip]').forEach(element => {
            element.addEventListener('mouseenter', (e) => {
                const tooltip = document.createElement('div');
                tooltip.className = 'tooltip-content';
                tooltip.textContent = e.target.getAttribute('data-tooltip');
                e.target.appendChild(tooltip);
            });
            
            element.addEventListener('mouseleave', (e) => {
                const tooltip = e.target.querySelector('.tooltip-content');
                if (tooltip) {
                    tooltip.remove();
                }
            });
        });
    },
    
    // Utility functions
    utils: {
        // Format time duration
        formatDuration(seconds) {
            const hours = Math.floor(seconds / 3600);
            const minutes = Math.floor((seconds % 3600) / 60);
            const secs = seconds % 60;
            
            if (hours > 0) {
                return `${hours}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
            }
            return `${minutes}:${secs.toString().padStart(2, '0')}`;
        },
        
        // Format date
        formatDate(date) {
            return new Date(date).toLocaleDateString();
        },
        
        // Format datetime
        formatDateTime(date) {
            return new Date(date).toLocaleString();
        },
        
        // Debounce function
        debounce(func, wait) {
            let timeout;
            return function executedFunction(...args) {
                const later = () => {
                    clearTimeout(timeout);
                    func(...args);
                };
                clearTimeout(timeout);
                timeout = setTimeout(later, wait);
            };
        },
        
        // Throttle function
        throttle(func, limit) {
            let inThrottle;
            return function() {
                const args = arguments;
                const context = this;
                if (!inThrottle) {
                    func.apply(context, args);
                    inThrottle = true;
                    setTimeout(() => inThrottle = false, limit);
                }
            };
        },
        
        // Copy to clipboard
        async copyToClipboard(text) {
            try {
                await navigator.clipboard.writeText(text);
                ExamPlatform.showMessage('Copied to clipboard', 'success', 2000);
            } catch (err) {
                console.error('Failed to copy: ', err);
                ExamPlatform.showMessage('Failed to copy to clipboard', 'error');
            }
        },
        
        // Generate random ID
        generateId() {
            return Math.random().toString(36).substr(2, 9);
        }
    }
};

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.ExamPlatform.init();
});

// Add CSS for alert close button
const style = document.createElement('style');
style.textContent = `
    .alert {
        position: relative;
        padding-right: 3rem;
        margin-bottom: 0.5rem;
    }
    
    .alert-close {
        position: absolute;
        top: 0.5rem;
        right: 0.75rem;
        background: none;
        border: none;
        font-size: 1.25rem;
        cursor: pointer;
        color: inherit;
        opacity: 0.7;
        line-height: 1;
        padding: 0;
        width: 1.5rem;
        height: 1.5rem;
        display: flex;
        align-items: center;
        justify-content: center;
    }
    
    .alert-close:hover {
        opacity: 1;
    }
`;
document.head.appendChild(style);