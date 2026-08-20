/* =========================================================
   AI CHATBOT WIDGET

   Talks to Django at the URLs injected in
   window.CHATBOT_ENDPOINTS (see templates/partials/chatbot_widget.html).

   Django calls Groq server-side -- no API key is ever present in
   this file or anywhere else in the browser.

   Features: text input, send button, Enter key, conversation
   history (restored from the server on load), typing indicator,
   error handling, clear conversation.
========================================================= */

(function () {

    const ENDPOINTS = window.CHATBOT_ENDPOINTS || {};
    const CSRF = window.CSRF_TOKEN || "";

    let busy = false;
    let historyLoaded = false;


    function el(id) {
        return document.getElementById(id);
    }


    // -----------------------------------------------------
    // Open / close
    // -----------------------------------------------------

    window.openChat = function () {
        const box = el("chatBox");
        if (!box) return;

        box.style.display = "flex";

        const input = el("userMessage");
        if (input) input.focus();

        if (!historyLoaded) {
            historyLoaded = true;
            loadHistory();
        }
    };


    window.closeChat = function () {
        const box = el("chatBox");
        if (box) box.style.display = "none";
    };


    // -----------------------------------------------------
    // Rendering
    // -----------------------------------------------------

    function appendMessage(text, sender, isFallback) {
        const body = el("chatBody");
        if (!body) return null;

        const bubble = document.createElement("div");
        bubble.className = sender === "user" ? "user-message" : "bot-message";

        if (isFallback) bubble.classList.add("bot-message-fallback");

        // textContent, not innerHTML -- model output is never trusted as markup.
        bubble.textContent = text;

        body.appendChild(bubble);
        body.scrollTop = body.scrollHeight;

        return bubble;
    }


    function appendError(text) {
        const bubble = appendMessage(text, "bot");
        if (bubble) bubble.classList.add("chat-error");
        return bubble;
    }


    function showTyping() {
        const body = el("chatBody");
        if (!body) return null;

        const typing = document.createElement("div");
        typing.className = "chat-typing";
        typing.id = "chatTypingIndicator";
        typing.innerHTML = "<span></span><span></span><span></span>";

        body.appendChild(typing);
        body.scrollTop = body.scrollHeight;

        return typing;
    }


    function setDisabled(disabled) {
        const input = el("userMessage");
        const button = el("chatSendBtn");

        if (input) input.disabled = disabled;
        if (button) button.disabled = disabled;
    }


    // -----------------------------------------------------
    // Server calls
    // -----------------------------------------------------

    async function loadHistory() {
        if (!ENDPOINTS.history) return;

        try {
            const response = await fetch(ENDPOINTS.history);
            const data = await response.json();

            if (!data || !data.success || !data.messages || !data.messages.length) {
                return;
            }

            const body = el("chatBody");
            if (body) body.innerHTML = "";

            data.messages.forEach(function (message) {
                appendMessage(
                    message.content,
                    message.role === "user" ? "user" : "bot",
                    message.role === "assistant" && message.used_ai === false
                );
            });

        } catch (error) {
            console.warn("Could not restore chat history:", error);
        }
    }


    window.sendMessage = async function () {

        if (busy) return;

        const input = el("userMessage");
        if (!input) return;

        const message = input.value.trim();
        if (!message) return;

        appendMessage(message, "user");
        input.value = "";

        busy = true;
        setDisabled(true);

        const typing = showTyping();

        try {
            const response = await fetch(ENDPOINTS.send, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": CSRF
                },
                body: JSON.stringify({ message: message })
            });

            const data = await response.json().catch(function () { return null; });

            if (typing) typing.remove();

            if (!response.ok || !data || !data.success) {
                appendError(
                    (data && data.error) ||
                    "The assistant is unavailable right now. Please try again shortly."
                );
            } else {
                appendMessage(data.answer, "bot", data.used_ai === false);
            }

        } catch (error) {
            if (typing) typing.remove();
            appendError(
                "Could not reach the server. Check that Django is running and try again."
            );
            console.error("Chatbot error:", error);
        }

        busy = false;
        setDisabled(false);
        input.focus();
    };


    async function clearConversation() {
        if (!ENDPOINTS.clear) return;

        try {
            await fetch(ENDPOINTS.clear, {
                method: "POST",
                headers: { "X-CSRFToken": CSRF }
            });
        } catch (error) {
            console.warn("Could not clear conversation:", error);
        }

        const body = el("chatBody");

        if (body) {
            body.innerHTML =
                '<div class="bot-message">Conversation cleared. ' +
                'Ask me anything about your Kumbh Mela trip.</div>';
        }
    }


    // -----------------------------------------------------
    // Wiring
    // -----------------------------------------------------

    function init() {
        const input = el("userMessage");

        if (input) {
            input.addEventListener("keydown", function (event) {
                if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    window.sendMessage();
                }
            });
        }

        const clearBtn = el("chatClearBtn");
        if (clearBtn) clearBtn.addEventListener("click", clearConversation);

        // The full-page chat view marks itself so history loads immediately.
        if (document.body.classList.contains("chatbot-page")) {
            historyLoaded = true;
        }
    }


    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }

})();
