/**
 * API client for the Proctored Exam Platform
 */

window.ExamPlatform.API = {
    // Base API configuration
    baseURL: '/api/v1',
    
    // Authentication endpoints
    auth: {
        async login(username, password) {
            return this.request('/auth/login/', {
                method: 'POST',
                body: { username, password }
            });
        },
        
        async register(userData) {
            return this.request('/auth/register/', {
                method: 'POST',
                body: userData
            });
        },
        
        async logout() {
            return this.request('/auth/logout/', {
                method: 'POST'
            });
        },
        
        async getProfile() {
            return this.request('/auth/profile/');
        },
        
        async updateProfile(profileData) {
            return this.request('/auth/profile/', {
                method: 'PUT',
                body: profileData
            });
        }
    },
    
    // Exam endpoints
    exams: {
        async list(params = {}) {
            const queryString = new URLSearchParams(params).toString();
            const url = queryString ? `/exams/?${queryString}` : '/exams/';
            return this.request(url);
        },
        
        async get(examId) {
            return this.request(`/exams/${examId}/`);
        },
        
        async create(examData) {
            return this.request('/exams/', {
                method: 'POST',
                body: examData
            });
        },
        
        async update(examId, examData) {
            return this.request(`/exams/${examId}/`, {
                method: 'PUT',
                body: examData
            });
        },
        
        async delete(examId) {
            return this.request(`/exams/${examId}/`, {
                method: 'DELETE'
            });
        },
        
        async start(examId) {
            return this.request(`/exams/${examId}/start/`, {
                method: 'POST'
            });
        },
        
        async submit(sessionId) {
            return this.request(`/exams/sessions/${sessionId}/submit/`, {
                method: 'POST'
            });
        },
        
        async getSession(sessionId) {
            return this.request(`/exams/sessions/${sessionId}/`);
        },
        
        async submitAnswer(sessionId, answerData) {
            return this.request(`/exams/sessions/${sessionId}/answers/`, {
                method: 'POST',
                body: answerData
            });
        }
    },
    
    // Proctoring endpoints
    proctoring: {
        async startSession(examSessionId) {
            return this.request(`/proctoring/sessions/${examSessionId}/start/`, {
                method: 'POST'
            });
        },
        
        async stopSession(proctoringSessionId) {
            return this.request(`/proctoring/sessions/${proctoringSessionId}/stop/`, {
                method: 'POST'
            });
        },
        
        async uploadVideo(proctoringSessionId, videoData) {
            return this.request(`/proctoring/sessions/${proctoringSessionId}/video/`, {
                method: 'POST',
                body: videoData
            });
        },
        
        async uploadAudio(proctoringSessionId, audioData) {
            return this.request(`/proctoring/sessions/${proctoringSessionId}/audio/`, {
                method: 'POST',
                body: audioData
            });
        },
        
        async uploadScreenshot(proctoringSessionId, screenshotData) {
            return this.request(`/proctoring/sessions/${proctoringSessionId}/screenshot/`, {
                method: 'POST',
                body: screenshotData
            });
        },
        
        async getIncidents(proctoringSessionId) {
            return this.request(`/proctoring/sessions/${proctoringSessionId}/incidents/`);
        }
    },
    
    // Evaluation endpoints
    evaluation: {
        async getResults(examId) {
            return this.request(`/evaluation/results/?exam=${examId}`);
        },
        
        async getGradingQueue() {
            return this.request('/evaluation/grading/queue/');
        },
        
        async submitGrade(answerId, gradeData) {
            return this.request(`/evaluation/grading/${answerId}/`, {
                method: 'POST',
                body: gradeData
            });
        },
        
        async generateReport(examId) {
            return this.request(`/evaluation/reports/${examId}/`);
        }
    },
    
    // Admin endpoints
    admin: {
        async getDashboardData() {
            return this.request('/admin/dashboard/');
        },
        
        async getUsers(params = {}) {
            const queryString = new URLSearchParams(params).toString();
            const url = queryString ? `/admin/users/?${queryString}` : '/admin/users/';
            return this.request(url);
        },
        
        async getIncidents(params = {}) {
            const queryString = new URLSearchParams(params).toString();
            const url = queryString ? `/admin/incidents/?${queryString}` : '/admin/incidents/';
            return this.request(url);
        },
        
        async getMonitoring() {
            return this.request('/admin/monitoring/');
        }
    },
    
    // Generic request method
    async request(endpoint, options = {}) {
        const url = endpoint.startsWith('http') ? endpoint : this.baseURL + endpoint;
        
        const defaultOptions = {
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': ExamPlatform.config.csrfToken
            }
        };
        
        // Merge options
        const mergedOptions = {
            ...defaultOptions,
            ...options
        };
        
        // Handle request body
        if (mergedOptions.body && typeof mergedOptions.body === 'object') {
            mergedOptions.body = JSON.stringify(mergedOptions.body);
        }
        
        try {
            const response = await fetch(url, mergedOptions);
            
            // Handle different response types
            const contentType = response.headers.get('content-type');
            let data;
            
            if (contentType && contentType.includes('application/json')) {
                data = await response.json();
            } else {
                data = await response.text();
            }
            
            if (!response.ok) {
                throw new Error(data.message || data.error || `HTTP ${response.status}`);
            }
            
            return {
                ok: true,
                status: response.status,
                data: data
            };
            
        } catch (error) {
            console.error('API Request failed:', error);
            return {
                ok: false,
                error: error.message,
                status: error.status || 0
            };
        }
    },
    
    // File upload helper
    async uploadFile(endpoint, file, additionalData = {}) {
        const formData = new FormData();
        formData.append('file', file);
        
        // Add additional data
        Object.keys(additionalData).forEach(key => {
            formData.append(key, additionalData[key]);
        });
        
        return fetch(this.baseURL + endpoint, {
            method: 'POST',
            headers: {
                'X-CSRFToken': ExamPlatform.config.csrfToken
            },
            body: formData
        });
    },
    
    // WebSocket helper for real-time features
    createWebSocket(endpoint) {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws${endpoint}`;
        
        const ws = new WebSocket(wsUrl);
        
        ws.onopen = () => {
            console.log('WebSocket connected:', endpoint);
        };
        
        ws.onclose = () => {
            console.log('WebSocket disconnected:', endpoint);
        };
        
        ws.onerror = (error) => {
            console.error('WebSocket error:', error);
        };
        
        return ws;
    }
};

// Extend the API object to the main namespace
Object.assign(window.ExamPlatform, {
    api: window.ExamPlatform.API
});