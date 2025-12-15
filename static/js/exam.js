/**
 * Simple Exam JavaScript for College Project
 * Handles exam taking functionality with basic features
 */

// Exam state management
class SimpleExamManager {
    constructor() {
        this.currentQuestion = 0;
        this.answers = {};
        this.flaggedQuestions = new Set();
        this.timeRemaining = 0;
        this.timerInterval = null;
        this.examData = null;
    }

    // Initialize exam from page data
    init(examData) {
        this.examData = examData;
        this.timeRemaining = examData.time_remaining;
        this.setupEventListeners();
        this.startTimer();
        this.loadQuestion(0);
        this.generateQuestionNavigation();
    }

    // Setup basic event listeners
    setupEventListeners() {
        // Prevent accidental page leave
        window.addEventListener('beforeunload', (e) => {
            e.preventDefault();
            e.returnValue = 'Are you sure you want to leave the exam?';
        });

        // Auto-save on input changes
        document.addEventListener('change', () => {
            this.saveCurrentAnswer();
        });

        document.addEventListener('input', () => {
            this.saveCurrentAnswer();
        });
    }

    // Timer functionality
    startTimer() {
        this.updateTimerDisplay();
        this.timerInterval = setInterval(() => {
            this.timeRemaining--;
            this.updateTimerDisplay();

            // Auto-submit when time runs out
            if (this.timeRemaining <= 0) {
                this.autoSubmitExam();
            }

            // Warnings
            if (this.timeRemaining === 300) { // 5 minutes
                this.showWarning('5 minutes remaining!');
            } else if (this.timeRemaining === 60) { // 1 minute
                this.showWarning('1 minute remaining!');
            }
        }, 1000);
    }

    updateTimerDisplay() {
        const timer = document.getElementById('timer');
        if (!timer) return;

        const hours = Math.floor(this.timeRemaining / 3600);
        const minutes = Math.floor((this.timeRemaining % 3600) / 60);
        const seconds = this.timeRemaining % 60;

        let display = '';
        if (hours > 0) {
            display = `${hours}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
        } else {
            display = `${minutes}:${seconds.toString().padStart(2, '0')}`;
        }

        timer.textContent = display;

        // Change timer color based on time remaining
        timer.className = 'timer';
        if (this.timeRemaining <= 60) {
            timer.classList.add('danger');
        } else if (this.timeRemaining <= 300) {
            timer.classList.add('warning');
        }
    }

    // Question navigation
    generateQuestionNavigation() {
        const nav = document.getElementById('question-nav');
        if (!nav || !this.examData) return;

        nav.innerHTML = '';
        this.examData.questions.forEach((question, index) => {
            const btn = document.createElement('button');
            btn.className = 'question-nav-btn';
            btn.textContent = index + 1;
            btn.onclick = () => this.goToQuestion(index);
            nav.appendChild(btn);
        });

        this.updateQuestionNavigation();
    }

    updateQuestionNavigation() {
        const buttons = document.querySelectorAll('.question-nav-btn');
        buttons.forEach((btn, index) => {
            btn.className = 'question-nav-btn';

            if (index === this.currentQuestion) {
                btn.classList.add('current');
            } else if (this.answers[index] !== undefined && this.answers[index] !== '') {
                btn.classList.add('answered');
            }

            if (this.flaggedQuestions.has(index)) {
                btn.classList.add('flagged');
            }
        });
    }

    // Question loading and navigation
    loadQuestion(index) {
        if (!this.examData || index < 0 || index >= this.examData.questions.length) return;

        this.saveCurrentAnswer();
        this.currentQuestion = index;
        const question = this.examData.questions[index];

        // Update question counter
        const counter = document.getElementById('current-question-num');
        if (counter) {
            counter.textContent = index + 1;
        }

        // Generate question HTML
        this.renderQuestion(question, index);
        this.updateNavigationButtons();
        this.updateQuestionNavigation();
        this.updateFlagButton();
    }

    renderQuestion(question, index) {
        const container = document.getElementById('question-container');
        if (!container) return;

        let html = `
            <div class="question-header">
                <div class="question-number">Question ${index + 1}</div>
                <div class="question-points">${question.points} points</div>
            </div>
            <div class="question-content">${question.content}</div>
        `;

        if (question.type === 'mcq' && question.options) {
            html += '<div class="question-options">';
            question.options.forEach((option, optionIndex) => {
                const letter = String.fromCharCode(65 + optionIndex);
                const isSelected = this.answers[index] == option.id;
                
                html += `
                    <div class="option-item ${isSelected ? 'selected' : ''}" onclick="examManager.selectOption(${option.id})">
                        <input type="radio" name="question-${question.id}" value="${option.id}" 
                               class="option-radio" ${isSelected ? 'checked' : ''}>
                        <div class="option-letter">${letter}</div>
                        <div class="option-text">${option.content}</div>
                    </div>
                `;
            });
            html += '</div>';
        } else if (question.type === 'descriptive') {
            const savedAnswer = this.answers[index] || '';
            html += `
                <textarea class="descriptive-answer" 
                          placeholder="Enter your answer here..." 
                          oninput="examManager.updateWordCount(this)">${savedAnswer}</textarea>
            `;
            if (question.word_limit) {
                html += `<div class="word-count">0 / ${question.word_limit} words</div>`;
            }
        }

        container.innerHTML = html;

        // Update word count for descriptive questions
        if (question.type === 'descriptive') {
            const textarea = container.querySelector('.descriptive-answer');
            if (textarea) {
                this.updateWordCount(textarea);
            }
        }
    }

    // Answer handling
    selectOption(optionId) {
        this.answers[this.currentQuestion] = optionId;

        // Update UI
        document.querySelectorAll('.option-item').forEach(item => {
            item.classList.remove('selected');
        });

        const selectedItem = document.querySelector(`input[value="${optionId}"]`).closest('.option-item');
        if (selectedItem) {
            selectedItem.classList.add('selected');
        }

        this.updateQuestionNavigation();
        this.showAutoSaveStatus();
    }

    saveCurrentAnswer() {
        if (!this.examData) return;

        const question = this.examData.questions[this.currentQuestion];
        
        if (question.type === 'mcq') {
            const selected = document.querySelector('input[type="radio"]:checked');
            if (selected) {
                this.answers[this.currentQuestion] = selected.value;
            }
        } else if (question.type === 'descriptive') {
            const textarea = document.querySelector('.descriptive-answer');
            if (textarea) {
                this.answers[this.currentQuestion] = textarea.value;
            }
        }

        this.updateQuestionNavigation();
    }

    // Navigation functions
    goToQuestion(index) {
        this.loadQuestion(index);
    }

    previousQuestion() {
        if (this.currentQuestion > 0) {
            this.loadQuestion(this.currentQuestion - 1);
        }
    }

    nextQuestion() {
        if (this.currentQuestion < this.examData.questions.length - 1) {
            this.loadQuestion(this.currentQuestion + 1);
        }
    }

    updateNavigationButtons() {
        const prevBtn = document.getElementById('prev-btn');
        const nextBtn = document.getElementById('next-btn');

        if (prevBtn) {
            prevBtn.disabled = this.currentQuestion === 0;
        }

        if (nextBtn) {
            if (this.currentQuestion === this.examData.questions.length - 1) {
                nextBtn.innerHTML = 'Review <i class="fas fa-eye"></i>';
            } else {
                nextBtn.innerHTML = 'Next <i class="fas fa-chevron-right"></i>';
            }
        }
    }

    // Flag functionality
    toggleFlag() {
        if (this.flaggedQuestions.has(this.currentQuestion)) {
            this.flaggedQuestions.delete(this.currentQuestion);
        } else {
            this.flaggedQuestions.add(this.currentQuestion);
        }

        this.updateFlagButton();
        this.updateQuestionNavigation();
    }

    updateFlagButton() {
        const flagBtn = document.getElementById('flag-btn');
        if (!flagBtn) return;

        if (this.flaggedQuestions.has(this.currentQuestion)) {
            flagBtn.classList.add('flagged');
            flagBtn.innerHTML = '<i class="fas fa-flag"></i> Unflag Question';
        } else {
            flagBtn.classList.remove('flagged');
            flagBtn.innerHTML = '<i class="fas fa-flag"></i> Flag Question';
        }
    }

    // Word count for descriptive questions
    updateWordCount(textarea) {
        const words = textarea.value.trim().split(/\s+/).filter(word => word.length > 0);
        const wordCount = words.length;

        const wordCountDiv = document.querySelector('.word-count');
        if (wordCountDiv) {
            const question = this.examData.questions[this.currentQuestion];
            const limit = question.word_limit;
            wordCountDiv.textContent = `${wordCount}${limit ? ' / ' + limit : ''} words`;

            if (limit && wordCount > limit) {
                wordCountDiv.style.color = '#e53e3e';
            } else {
                wordCountDiv.style.color = '#718096';
            }
        }

        // Save answer
        this.answers[this.currentQuestion] = textarea.value;
        this.updateQuestionNavigation();
    }

    // Auto-save indication
    showAutoSaveStatus() {
        const saveStatus = document.getElementById('save-status');
        const saveText = document.getElementById('save-text');

        if (saveStatus && saveText) {
            saveStatus.className = 'save-status saving';
            saveText.textContent = 'Saving...';

            setTimeout(() => {
                saveStatus.className = 'save-status';
                saveText.textContent = 'Auto-saved';
            }, 1000);
        }
    }

    // Exam submission
    submitExam() {
        if (!confirm('Are you sure you want to submit your exam? You cannot change your answers after submission.')) {
            return;
        }

        this.saveCurrentAnswer();
        clearInterval(this.timerInterval);

        // Show loading state
        document.body.innerHTML = `
            <div style="display: flex; justify-content: center; align-items: center; height: 100vh; flex-direction: column; background: #f8fafc;">
                <div style="background: white; padding: 3rem; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); text-align: center;">
                    <div style="font-size: 3rem; color: #667eea; margin-bottom: 1rem;">
                        <i class="fas fa-spinner fa-spin"></i>
                    </div>
                    <h2 style="margin-bottom: 1rem; color: #2d3748;">Submitting Your Exam</h2>
                    <p style="color: #718096;">Please wait while we process your answers...</p>
                </div>
            </div>
        `;

        // Simulate submission (in real app, this would be an API call)
        setTimeout(() => {
            // For demo, redirect to a mock results page
            window.location.href = `/exams/results/${this.examData.session_id}/`;
        }, 2000);
    }

    autoSubmitExam() {
        alert('Time is up! Your exam will be automatically submitted.');
        this.submitExam();
    }

    // Utility functions
    showWarning(message) {
        // Simple alert for warnings (could be enhanced with better UI)
        if (document.visibilityState === 'visible') {
            alert(message);
        }
    }
}

// Global exam manager instance
let examManager = new SimpleExamManager();

// Global functions for template onclick handlers
function previousQuestion() {
    examManager.previousQuestion();
}

function nextQuestion() {
    examManager.nextQuestion();
}

function toggleFlag() {
    examManager.toggleFlag();
}

function submitExam() {
    examManager.submitExam();
}

// Initialize when page loads
document.addEventListener('DOMContentLoaded', function() {
    const examDataElement = document.getElementById('exam-data');
    if (examDataElement) {
        try {
            const examData = JSON.parse(examDataElement.textContent);
            examManager.init(examData);
        } catch (error) {
            console.error('Failed to load exam data:', error);
            alert('Failed to load exam data. Please refresh the page.');
        }
    }
});