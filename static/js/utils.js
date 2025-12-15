/**
 * Utility functions for the Proctored Exam Platform
 */

// DOM utilities
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => document.querySelectorAll(selector);

// Wait for DOM to be ready
const ready = (callback) => {
    if (document.readyState !== 'loading') {
        callback();
    } else {
        document.addEventListener('DOMContentLoaded', callback);
    }
};

// CSRF token utilities
const getCSRFToken = () => {
    const token = document.querySelector('[name=csrfmiddlewaretoken]');
    return token ? token.value : document.querySelector('meta[name="csrf-token"]')?.content;
};

// HTTP request utilities
const request = async (url, options = {}) => {
    const defaults = {
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCSRFToken(),
        },
    };

    const config = {
        ...defaults,
        ...options,
        headers: {
            ...defaults.headers,
            ...options.headers,
        },
    };

    try {
        const response = await fetch(url, config);
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const contentType = response.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            return await response.json();
        }
        
        return await response.text();
    } catch (error) {
        console.error('Request failed:', error);
        throw error;
    }
};

// Convenience methods for different HTTP verbs
const get = (url, options = {}) => request(url, { ...options, method: 'GET' });
const post = (url, data, options = {}) => request(url, { 
    ...options, 
    method: 'POST', 
    body: JSON.stringify(data) 
});
const put = (url, data, options = {}) => request(url, { 
    ...options, 
    method: 'PUT', 
    body: JSON.stringify(data) 
});
const del = (url, options = {}) => request(url, { ...options, method: 'DELETE' });

// Form utilities
const serializeForm = (form) => {
    const formData = new FormData(form);
    const data = {};
    
    for (let [key, value] of formData.entries()) {
        if (data[key]) {
            // Handle multiple values (like checkboxes)
            if (Array.isArray(data[key])) {
                data[key].push(value);
            } else {
                data[key] = [data[key], value];
            }
        } else {
            data[key] = value;
        }
    }
    
    return data;
};

// Validation utilities
const validateEmail = (email) => {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
};

const validatePassword = (password) => {
    return password.length >= 8;
};

// UI utilities
const showMessage = (message, type = 'info', duration = 5000) => {
    const messageContainer = $('.messages') || createMessageContainer();
    
    const messageEl = document.createElement('div');
    messageEl.className = `alert alert-${type}`;
    messageEl.innerHTML = `
        <i class="fas fa-${getMessageIcon(type)}"></i>
        <span>${message}</span>
        <button onclick="this.parentElement.remove()" style="margin-left: auto; background: none; border: none; color: inherit; cursor: pointer; font-size: 1.25rem;">
            <i class="fas fa-times"></i>
        </button>
    `;
    
    messageContainer.appendChild(messageEl);
    
    // Auto-remove after duration
    if (duration > 0) {
        setTimeout(() => {
            if (messageEl.parentNode) {
                messageEl.remove();
            }
        }, duration);
    }
    
    return messageEl;
};

const createMessageContainer = () => {
    let container = $('.messages');
    if (!container) {
        container = document.createElement('div');
        container.className = 'messages';
        
        const main = $('main') || $('body');
        const firstChild = main.firstElementChild;
        if (firstChild) {
            main.insertBefore(container, firstChild);
        } else {
            main.appendChild(container);
        }
    }
    return container;
};

const getMessageIcon = (type) => {
    const icons = {
        success: 'check-circle',
        error: 'exclamation-circle',
        warning: 'exclamation-triangle',
        info: 'info-circle'
    };
    return icons[type] || 'info-circle';
};

// Loading states
const showLoading = (element, text = 'Loading...') => {
    const originalContent = element.innerHTML;
    element.dataset.originalContent = originalContent;
    element.innerHTML = `
        <i class="fas fa-spinner fa-spin"></i>
        ${text}
    `;
    element.disabled = true;
    element.classList.add('loading');
};

const hideLoading = (element) => {
    if (element.dataset.originalContent) {
        element.innerHTML = element.dataset.originalContent;
        delete element.dataset.originalContent;
    }
    element.disabled = false;
    element.classList.remove('loading');
};

// Local storage utilities
const storage = {
    get: (key, defaultValue = null) => {
        try {
            const item = localStorage.getItem(key);
            return item ? JSON.parse(item) : defaultValue;
        } catch (error) {
            console.error('Error reading from localStorage:', error);
            return defaultValue;
        }
    },
    
    set: (key, value) => {
        try {
            localStorage.setItem(key, JSON.stringify(value));
            return true;
        } catch (error) {
            console.error('Error writing to localStorage:', error);
            return false;
        }
    },
    
    remove: (key) => {
        try {
            localStorage.removeItem(key);
            return true;
        } catch (error) {
            console.error('Error removing from localStorage:', error);
            return false;
        }
    },
    
    clear: () => {
        try {
            localStorage.clear();
            return true;
        } catch (error) {
            console.error('Error clearing localStorage:', error);
            return false;
        }
    }
};

// Date utilities
const formatDate = (date, format = 'short') => {
    const d = new Date(date);
    
    const formats = {
        short: { 
            year: 'numeric', 
            month: 'short', 
            day: 'numeric' 
        },
        long: { 
            year: 'numeric', 
            month: 'long', 
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        },
        time: {
            hour: '2-digit',
            minute: '2-digit'
        }
    };
    
    return d.toLocaleDateString('en-US', formats[format] || formats.short);
};

const timeAgo = (date) => {
    const now = new Date();
    const past = new Date(date);
    const diffInSeconds = Math.floor((now - past) / 1000);
    
    const intervals = {
        year: 31536000,
        month: 2592000,
        week: 604800,
        day: 86400,
        hour: 3600,
        minute: 60
    };
    
    for (let [unit, seconds] of Object.entries(intervals)) {
        const interval = Math.floor(diffInSeconds / seconds);
        if (interval >= 1) {
            return `${interval} ${unit}${interval > 1 ? 's' : ''} ago`;
        }
    }
    
    return 'Just now';
};

// Debounce utility
const debounce = (func, wait, immediate = false) => {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            timeout = null;
            if (!immediate) func(...args);
        };
        const callNow = immediate && !timeout;
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
        if (callNow) func(...args);
    };
};

// Throttle utility
const throttle = (func, limit) => {
    let inThrottle;
    return function(...args) {
        if (!inThrottle) {
            func.apply(this, args);
            inThrottle = true;
            setTimeout(() => inThrottle = false, limit);
        }
    };
};

// URL utilities
const getUrlParams = () => {
    const params = new URLSearchParams(window.location.search);
    const result = {};
    for (let [key, value] of params.entries()) {
        result[key] = value;
    }
    return result;
};

const updateUrlParams = (params) => {
    const url = new URL(window.location);
    Object.entries(params).forEach(([key, value]) => {
        if (value === null || value === undefined || value === '') {
            url.searchParams.delete(key);
        } else {
            url.searchParams.set(key, value);
        }
    });
    window.history.replaceState({}, '', url);
};

// Copy to clipboard
const copyToClipboard = async (text) => {
    try {
        await navigator.clipboard.writeText(text);
        showMessage('Copied to clipboard!', 'success', 2000);
        return true;
    } catch (error) {
        console.error('Failed to copy to clipboard:', error);
        showMessage('Failed to copy to clipboard', 'error', 3000);
        return false;
    }
};

// Export utilities for global use
window.Utils = {
    $,
    $$,
    ready,
    getCSRFToken,
    request,
    get,
    post,
    put,
    del,
    serializeForm,
    validateEmail,
    validatePassword,
    showMessage,
    showLoading,
    hideLoading,
    storage,
    formatDate,
    timeAgo,
    debounce,
    throttle,
    getUrlParams,
    updateUrlParams,
    copyToClipboard
};

// Auto-initialize common functionality
ready(() => {
    // Auto-dismiss alerts after 5 seconds
    $$('.alert').forEach(alert => {
        if (!alert.querySelector('button')) {
            setTimeout(() => {
                if (alert.parentNode) {
                    alert.remove();
                }
            }, 5000);
        }
    });
    
    // Add loading states to forms
    $$('form').forEach(form => {
        form.addEventListener('submit', (e) => {
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn && !submitBtn.disabled) {
                showLoading(submitBtn, 'Processing...');
            }
        });
    });
    
    // Add copy functionality to code blocks
    $$('code, pre').forEach(codeBlock => {
        if (codeBlock.textContent.length > 10) {
            codeBlock.style.cursor = 'pointer';
            codeBlock.title = 'Click to copy';
            codeBlock.addEventListener('click', () => {
                copyToClipboard(codeBlock.textContent);
            });
        }
    });
});