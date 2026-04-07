let currentChat = null;
let lastAssistantMessage = ""; // store last assistant reply for replay

/* ===== INIT ===== */
window.onload = () => {
    loadChats();
};

/* ===== LOAD CHAT LIST ===== */
async function loadChats() {
    try {
        const res = await fetch("/api/chats");
        const chats = await res.json();
        const history = document.getElementById("chatHistory");
        history.innerHTML = "";

        const keys = Object.keys(chats);

        if (keys.length === 0) {
            await createNewChat();
            return;
        }

        keys.forEach(id => {
            const div = document.createElement("p");
            div.innerText = `Chat ${id}`;
            div.className = (id === currentChat) ? "active-chat" : "chat-item";
            div.onclick = () => loadMessages(id);
            history.appendChild(div);
        });

        if (!currentChat) {
            currentChat = keys[0];
        }
        await loadMessages(currentChat);
    } catch (error) {
        console.error("Failed to load chats:", error);
    }
}

/* ===== CREATE NEW CHAT ===== */
async function createNewChat() {
    try {
        const res = await fetch("/api/chats", { method: "POST" });
        const data = await res.json();
        currentChat = data.chat_id;
        await loadChats();
    } catch (error) {
        console.error("Failed to create new chat:", error);
    }
}

/* ===== LOAD MESSAGES ===== */
async function loadMessages(chatId) {
    try {
        currentChat = chatId;
        const res = await fetch("/api/chats");
        const chats = await res.json();
        const container = document.getElementById("chatContainer");
        container.innerHTML = "";

        if (!chats[chatId]) return;

        chats[chatId].forEach(msg => {
            appendMessage(msg.content, msg.role);
        });
    } catch (error) {
        console.error("Failed to load messages:", error);
    }
}

/* ===== SEND MESSAGE ===== */
async function sendMessage() {
    const input = document.getElementById("userInput");
    const userText = input.value.trim();
    if (!userText) return;

    appendMessage(userText, "user");
    input.value = "";

    const loading = document.createElement("div");
    loading.className = "message ai";
    loading.innerText = "Thinking...";
    document.getElementById("chatContainer").appendChild(loading);

    try {
        const res = await fetch("/api/message", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ chat_id: currentChat, message: userText })
        });
        const data = await res.json();
        loading.remove();
        appendMessage(data.response, "assistant");

        // NEW: show IPC sections if present
        if (data.ipc_sections && data.ipc_sections.length > 0) {
            data.ipc_sections.forEach(sec => {
                appendIPCSection(sec);
            });
        }

        if (data.chat_id) {
            currentChat = data.chat_id;
            await loadChats();
        }
    } catch (error) {
        loading.remove();
        appendMessage("⚠️ Unable to send message. Please try again.", "assistant");
        console.error("Message send error:", error);
    }
}

/* ===== APPEND MESSAGE ===== */
function appendMessage(text, role) {
    const container = document.getElementById("chatContainer");
    const message = document.createElement("div");
    message.className = `message ${role}`;
    message.innerText = text;
    container.appendChild(message);
    container.scrollTop = container.scrollHeight;

    // Automatically read assistant messages aloud
    if (role === "assistant") {
        lastAssistantMessage = text;
        readOutput(text);
    }
}

/* ===== APPEND IPC SECTION ===== */
function appendIPCSection(sec) {
    const container = document.getElementById("chatContainer");
    const box = document.createElement("div");
    box.className = "message assistant ipc";
    box.innerText = `📖 ${sec.Section}\nOffense: ${sec.Offense}\nDescription: ${sec.Description}\nPunishment: ${sec.Punishment}`;
    container.appendChild(box);
    container.scrollTop = container.scrollHeight;
}

/* ===== VOICE INPUT ===== */
function startVoiceInput() {
    if (!window.SpeechRecognition && !window.webkitSpeechRecognition) {
        alert("Voice input is not supported in this browser.");
        return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        document.getElementById("userInput").value = transcript;
    };

    recognition.onerror = (event) => {
        console.error("Speech recognition error:", event.error);
        alert("Voice input failed. Please try again.");
    };

    recognition.start();
}

/* ===== READ OUTPUT (Text-to-Speech) ===== */
function readOutput(text) {
    if (!('speechSynthesis' in window)) {
        console.warn("Text-to-speech not supported in this browser.");
        return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-US";
    utterance.rate = 1;
    utterance.pitch = 1;

    const voices = window.speechSynthesis.getVoices();
    if (voices.length > 0) {
        utterance.voice = voices.find(v => v.lang === "en-US") || voices[0];
    }

    window.speechSynthesis.cancel(); // stop any ongoing speech before starting new
    window.speechSynthesis.speak(utterance);
}

/* ===== SPEECH CONTROLS ===== */
function stopReading() {
    window.speechSynthesis.cancel();
}

function pauseReading() {
    if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
        window.speechSynthesis.pause();
    }
}

function resumeReading() {
    if (window.speechSynthesis.paused) {
        window.speechSynthesis.resume();
    }
}

function readAgain() {
    if (lastAssistantMessage) {
        readOutput(lastAssistantMessage);
    }
}

function toggleSpeech() {
    const btn = document.getElementById("toggleSpeechBtn");

    if (window.speechSynthesis.paused) {
        window.speechSynthesis.resume();
        btn.innerText = "⏸ Pause";
    } else if (window.speechSynthesis.speaking) {
        window.speechSynthesis.pause();
        btn.innerText = "▶ Resume";
    }
}
