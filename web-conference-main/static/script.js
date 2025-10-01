// Chat functionality
// Chat functionality
let chatHistory = [];
let currentHintLevel = 1;



// Function to create and append a message to the chat
function formatMessage(content) {
    // Convert markdown code blocks to formatted HTML
    let formattedContent = content.replace(
        /```(\w+)?\n([\s\S]*?)```/g,
        (match, language, code) => {
            return `<pre class="code-block ${language || ''}"><code>${escapeHtml(code.trim())}</code></pre>`;
        }
    );
    
    // Format bold text (for filenames)
    formattedContent = formattedContent.replace(
        /\*\*(.*?)\*\*/g,
        '<strong>$1</strong>'
    );
    
    return formattedContent;
}

function escapeHtml(unsafe) {
    return unsafe
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}




// 这个class option-button的format exercise-option class是那个quiz框 你看看要不要改



function formatExercise(exercise, exerciseId) {
    let exerciseHtml = `
        <div class="exercise-container">
            <div class="exercise-question">${exercise.question}</div>
    `;

    if (exercise.question_options) {
        try {
            const options = JSON.parse(exercise.question_options);
            exerciseHtml += '<div class="exercise-options">';
            for (const [key, value] of Object.entries(options)) {
                exerciseHtml += `
                    <div class="option">
                        <button class="option-button" onclick="submitAnswer('${key}')">${key}: ${value}</button> 
                    </div>
                `;
            }
            exerciseHtml += '</div>';
        } catch (e) {
            console.error('Error parsing options:', e);
            exerciseHtml += `<div class="exercise-options">${exercise.question_options}</div>`;
        }
    }

    exerciseHtml += `
        <div class="exercise-id">Exercise ID: ${exerciseId}</div>
        </div>
    `;

    return exerciseHtml;
}

function appendMessage(content, isUser, exercise = null, exerciseId = null) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${isUser ? 'user' : 'bot'}`;

    // Render the message content
    messageDiv.innerHTML = formatMessage(content);

    // If there's an exercise, append it after the message
    if (exercise) {
        const exerciseDiv = document.createElement('div');
        exerciseDiv.innerHTML = formatExercise(exercise, exerciseId);
        messageDiv.appendChild(exerciseDiv);
        currentExerciseId = exerciseId; // Store the current exercise ID
    }

    const chatMessages = document.getElementById('chatMessages');
    if (chatMessages) {
        chatMessages.appendChild(messageDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }
}

async function submitAnswer(answer) {
    if (!currentExerciseId) {
        console.error('No current exercise ID');
        return;
    }

    try {
        const response = await fetch('/api/submit_response', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                exercise_id: currentExerciseId,
                answer: answer
            })
        });

        const result = await response.json();
        console.log('Answer submission result:', result);
        
        // Display the result
        appendMessage(result.message, false);

        // Handle new exercise if present
        if (result.new_exercise) {
            appendMessage("", false, result.new_exercise, result.new_exercise.exercise_id);
        }

    } catch (error) {
        console.error('Error submitting answer:', error);
        appendMessage("Sorry, there was an error submitting your answer. Please try again.", false);
    }
}


function clearAndNotify(message) {
    chatHistory = [];
    const chatMessages = document.getElementById('chatMessages');
    if (chatMessages) {
        chatMessages.innerHTML = '';
        appendMessage(message, false);
    }
}

// Modified sendMessage function
window.sendMessage = async function() {
    const messageInput = document.getElementById('messageInput');
    const message = messageInput.value.trim();
    
    if (!message) return;
    
    // Clear the input and display the user's message
    messageInput.value = '';
    appendMessage(message, true);
    chatHistory.push({ role: "user", content: message });
    
    // Retrieve the selected assignment ID from sessionStorage.
    // If it doesn't exist, you can set a default (e.g., "HW1").
    const selectedAssignment = sessionStorage.getItem('selectedHomework') || 'HW1';
    const code = window.editor.getValue();
    console.log(code);
    console.log(selectedAssignment);
    console.log(message)
    
    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                question: message,
                code: code,
                assignment_id: selectedAssignment  // New field added to include the assignment ID
            })
        });
        
        const data = await response.json();
        console.log("data:", data);
        
        if (data.status === 'success') {
            // Display the chat messages
            if (data.messages && data.messages.length > 0) {
                const assistantMessage = data.messages.find(m => m.role === 'assistant');
                if (assistantMessage) {
                    appendMessage(assistantMessage.content, false);
                }
            }

            // Display the exercise if present
            if (data.exercise) {
                appendMessage("", false, data.exercise, data.exercise_id);
            }
        } else {
            appendMessage("Sorry, I encountered an error. Please try again.", false);
        }
    } catch (error) {
        console.error('Error:', error);
        appendMessage("Sorry, I encountered an error. Please try again.", false);
    }
}


const observerOptions = {
    root: null, // 默认值：viewport（视口）
    rootMargin: '0px', // 视口边距，无偏移
    threshold: 0.1 // 当元素 10% 可见时触发回调
};

const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
        if (entry.isIntersecting) {
            entry.target.style.opacity = '1';
            entry.target.style.transform = 'translateY(0)';
        }
    });
}, observerOptions);


// Auto-resize textarea
const messageInput = document.getElementById('messageInput');
if (messageInput) {
    messageInput.addEventListener('input', function() {
        this.style.height = 'auto';
        this.style.height = Math.min(this.scrollHeight, 150) + 'px';
    });
}


// Function to clear the chat
window.clearChat = function() {
    const chatMessages = document.getElementById('chatMessages');
    if (chatMessages) {
        chatMessages.innerHTML = ''; // Clear all messages
    }
    
    // Reset chat history
    chatHistory = [];
    
    // Optional: Add a system message indicating chat was cleared
    const clearMessage = document.createElement('div');
    clearMessage.className = 'message bot';
    clearMessage.textContent = 'Chat has been cleared.';
    chatMessages.appendChild(clearMessage);
}


// 打开弹窗
function openModal() {
    document.getElementById('loginModal').style.display = 'block';
}

// 关闭弹窗
function closeModal() {
    document.getElementById('loginModal').style.display = 'none';
}

// 注册功能
function register() {
    const email = document.getElementById('emailInput').value.trim();
    const nickname = document.getElementById('nicknameInput').value.trim();

    // 验证邮箱和昵称是否填写
    if (!email || !validateEmail(email)) {
        alert('Please enter a valid email address.');
        return;
    }

    if (!nickname) {
        alert('Please enter your nickname.');
        return;
    }

    // 更新页面标题
    const heroTitle = document.querySelector('.hero h1');
    if (heroTitle) {
        heroTitle.innerHTML = `Good Afternoon, ${nickname} `;
    }

    // 关闭弹窗
    closeModal();

    console.log(`Registered with Email: ${email}, Nickname: ${nickname}`);
}

// 验证邮箱格式
function validateEmail(email) {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return emailRegex.test(email);
}




// Redirect to chat.html when a course button is clicked
function redirectToChat(courseName) {
    // Optional: Store the course name for use on the chat page
    sessionStorage.setItem('selectedCourse', courseName);
    // Redirect to chat.html
    window.location.href = 'chat.html';
}


function togglePreview() {
    const documentContent = document.getElementById('documentContent');
    if (documentContent.classList.contains('hidden')) {
        documentContent.classList.remove('hidden');
    } else {
        documentContent.classList.add('hidden');
    }
}

function selectHomework(homeworkName) {
    sessionStorage.setItem('selectedHomework', homeworkName);
    location.href = 'chat.html';
}

// 在 chat.html 中显示作业信息
document.addEventListener('DOMContentLoaded', () => {

    // In chat.html or its JS file:

    const selectedHomework = sessionStorage.getItem('selectedHomework');
    if (!selectedHomework) {
        // Optionally, redirect back if no assignment was selected.
        alert("No assignment selected.");
        // window.location.href = 'index.html';
    } else {
        console.log("Selected assignment:", selectedHomework);
    }


    const initialMessage = `You selected ${selectedHomework}!I’m here to help you understand and complete your assignments. `;
    const chatMessages = document.getElementById('chatMessages');
    if (chatMessages) {
        chatMessages.innerHTML = '';
        appendMessage(initialMessage, false);
    }
    
    // Initialize all cards
    document.querySelectorAll('.card').forEach(card => {
        const answer = card.querySelector('.card-answer');
        if (answer) answer.style.maxHeight = '0';
    });


    if (selectedHomework && document.querySelector('.chat-page')) {
        const chatMessages = document.getElementById('chatMessages');
        if (chatMessages) {
            const homeworkMessage = document.createElement('div');
            homeworkMessage.className = 'message bot';
            //homeworkMessage.textContent = `You selected ${selectedHomework}!
//I’m here to help you understand and complete your assignments. `;
            chatMessages.appendChild(homeworkMessage);
        }
        //sessionStorage.removeItem('selectedHomework');
    }

    // Auto-resize textarea
    const messageInput = document.getElementById('messageInput');
    if (messageInput) {
        messageInput.addEventListener('input', function() {
            this.style.height = 'auto';
            this.style.height = Math.min(this.scrollHeight, 150) + 'px';
        });
    }

    // Bind button event
    const modalButton = document.querySelector('.button');
    if (modalButton) {
        modalButton.addEventListener('click', openModal);
    }
});

// Add this to your existing script.js file

function courseButtonTransition(event) {
    const clickedButton = event.target;
    const courseName = clickedButton.textContent.split('\n')[0].trim();
    const targetUrl = clickedButton.getAttribute('data-url') || '/static/chat.html';

    // Create a transition overlay
    const transitionOverlay = document.createElement('div');
    transitionOverlay.classList.add('course-transition-overlay');
    document.body.appendChild(transitionOverlay);

    // Style the clicked button
    clickedButton.classList.add('course-button-expanded');

    // Trigger reflow to ensure the animation happens
    transitionOverlay.offsetWidth;

    // Add animation classes
    transitionOverlay.classList.add('animate');
    clickedButton.classList.add('animate');

    // Redirect after animation completes
    setTimeout(() => {
        // Optionally store course information in session storage
        sessionStorage.setItem('selectedCourse', courseName);
        window.location.href = targetUrl;
    }, 800); // Match this with your CSS animation duration
}

function selectCourse(courseName) {
    sessionStorage.setItem('selectedCourse', courseName);
    window.location.href = '/static/hw.html'; // Navigate to hw.html
}




