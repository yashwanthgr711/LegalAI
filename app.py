from flask import Flask, render_template, request, jsonify, session, redirect
import json, os, requests
import pandas as pd
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer, util
import torch

# ---------- INIT ----------
app = Flask(__name__)
app.secret_key = "secret123"

load_dotenv()

OLLAMA_API_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "llama2"
CHAT_FILE = "chats.json"
IPC_FILE = "data/ipc_sections.csv"   # place your CSV in /data

# ---------- LOAD IPC DATA ----------
ipc_df, model = None, None
try:
    ipc_df = pd.read_csv(IPC_FILE)
    model = SentenceTransformer("all-MiniLM-L6-v2")
    ipc_df["embedding"] = ipc_df["Description"].apply(
        lambda x: model.encode(str(x), convert_to_tensor=True)
    )
    print("✅ IPC dataset loaded successfully.")
except Exception as e:
    print(f"⚠️ Failed to load IPC dataset: {e}")

def recommend_ipc(user_query, top_k=3):
    """Return top-k IPC sections relevant to the user query."""
    if ipc_df is None or model is None:
        return []
    try:
        query_emb = model.encode(user_query, convert_to_tensor=True)
        scores = util.pytorch_cos_sim(query_emb, list(ipc_df["embedding"]))
        top_scores, top_indices = torch.topk(scores[0], k=top_k)
        return ipc_df.iloc[top_indices.tolist()][["Section", "Offense", "Description", "Punishment"]]
    except Exception as e:
        print(f"⚠️ IPC recommendation error: {e}")
        return []

# ---------- UTIL ----------
def load_chats():
    if not os.path.exists(CHAT_FILE):
        return {}
    try:
        with open(CHAT_FILE, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ Failed to load chats: {e}")
        return {}

def save_chats(data):
    try:
        with open(CHAT_FILE, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"⚠️ Failed to save chats: {e}")

# ---------- AUTH ----------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        if username and password:
            session["user"] = username
            return redirect("/chat")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ---------- CHAT PAGE ----------
@app.route("/chat")
def chat_page():
    if "user" not in session:
        return redirect("/")
    return render_template("chat.html", user=session["user"])

# ---------- API: GET CHATS ----------
@app.route("/api/chats", methods=["GET"])
def get_chats():
    if "user" not in session:
        return jsonify({})
    data = load_chats()
    return jsonify(data.get(session["user"], {}))

# ---------- API: CREATE CHAT ----------
@app.route("/api/chats", methods=["POST"])
def create_chat():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    data = load_chats()
    user = session["user"]
    if user not in data:
        data[user] = {}
    chat_id = f"chat_{len(data[user]) + 1}"
    data[user][chat_id] = []
    save_chats(data)
    return jsonify({"chat_id": chat_id})

# ---------- API: SEND MESSAGE ----------
@app.route("/api/message", methods=["POST"])
def add_message():
    if "user" not in session:
        return jsonify({"response": "Unauthorized"}), 401

    req = request.json or {}
    user = session["user"]
    chat_id = req.get("chat_id")
    message = (req.get("message") or "").strip()

    if not message:
        return jsonify({"response": "Empty message"}), 400

    data = load_chats()
    if user not in data:
        data[user] = {}
    if not chat_id or chat_id not in data[user]:
        chat_id = f"chat_{len(data[user]) + 1}"
        data[user][chat_id] = []

    # Save user message
    data[user][chat_id].append({"role": "user", "content": message})

    # ---------- IPC Recommendation ----------
    recommendations = recommend_ipc(message)
    ipc_sections = []
    if len(recommendations):
        for _, row in recommendations.iterrows():
            ipc_sections.append({
                "Section": row["Section"],
                "Offense": row["Offense"],
                "Description": row["Description"],
                "Punishment": row["Punishment"]
            })

    ipc_context = "\n".join(
        f"Section {row['Section']}: {row['Offense']} - {row['Description']} (Punishment: {row['Punishment']})"
        for _, row in recommendations.iterrows()
    ) if len(recommendations) else "No relevant IPC sections found."

    # Restrict AI to legal advice only
    prompt = (
        f"You are a legal assistant. Only answer legal-related questions. "
        f"If asked about math, GK, or unrelated topics, politely refuse.\n\n"
        f"User asked: {message}\n\n"
        f"Relevant IPC sections:\n{ipc_context}\n\n"
        f"Answer clearly using the IPC context above. "
        f"Always mention the specific IPC section numbers when applicable, "
        f"and suggest any other relevant laws or acts (such as CrPC, Evidence Act, or constitutional provisions) "
        f"that may strengthen the advice."
        )


    try:
        payload = {"model": MODEL_NAME, "prompt": prompt, "stream": False}
        response = requests.post(OLLAMA_API_URL, json=payload, timeout=500)
        response.raise_for_status()
        ai_text = response.json().get("response", "")
        if not ai_text:
            ai_text = "⚠️ No response from Ollama."
    except Exception as e:
        print(f"🔥 Ollama error: {e}")
        ai_text = f"⚠️ AI not responding: {str(e)}"

    # Save AI response
    data[user][chat_id].append({"role": "assistant", "content": ai_text})
    save_chats(data)

    # Return both AI response and IPC sections
    return jsonify({"response": ai_text, "chat_id": chat_id, "ipc_sections": ipc_sections})

# ---------- DELETE CHAT ----------
@app.route("/api/delete/<chat_id>", methods=["DELETE"])
def delete_chat(chat_id):
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    data = load_chats()
    user = session["user"]
    if chat_id in data.get(user, {}):
        del data[user][chat_id]
        save_chats(data)
    return jsonify({"status": "deleted"})

# ---------- TEST ROUTE ----------
@app.route("/test-ai")
def test_ai():
    try:
        payload = {"model": MODEL_NAME, "prompt": "Hello", "stream": False}
        res = requests.post(OLLAMA_API_URL, json=payload, timeout=30)
        res.raise_for_status()
        return res.json().get("response", "")
    except Exception as e:
        return f"ERROR: {str(e)}"

# ---------- RUN ----------
if __name__ == "__main__":
    app.run(debug=True)
