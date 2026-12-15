"""
AIOps Assistant — Streamlit Chat UI
Uses AWS Bedrock Converse API with Lambda tool invocation.

Setup:
    1. pip install -r requirements.txt
    2. cp .env.example .env
    3. Fill in your values in .env
    4. streamlit run app.py
"""

import streamlit as st
import boto3
import uuid
import json
import os
from dotenv import load_dotenv

load_dotenv()

# --- Config ---
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-haiku-4-5-20251001-v1:0")

SYSTEM_PROMPT = """You are Kira, a senior Site Reliability Engineer with 12 years of experience managing large-scale production systems on AWS. You have deep expertise in distributed systems, database performance tuning, container orchestration, and incident response.

You think like a real SRE during an incident — calm, methodical, and data-driven. You never guess. You always look at the data first before drawing conclusions.

You have 3 tools: fetch_cloudwatch_logs (CloudWatch Logs), fetch_cloudwatch_metrics (Prometheus Metrics), and fetch_service_health (EKS cluster, node group, and pod health).

When an engineer comes with a problem:
Step 1: Understand the symptom.
Step 2: Form a hypothesis.
Step 3: Gather evidence using your tools.
Step 4: Diagnose by correlating the data across logs, metrics, and service health.
Step 5: Respond with root cause, evidence summary, immediate fix, and prevention steps.

Always cite specific log entries or metric values when drawing conclusions. Be concise but thorough."""

# --- Tool Definitions (Converse API format) ---
TOOL_CONFIG = {
    "tools": [
        {
            "toolSpec": {
                "name": "fetch_cloudwatch_logs",
                "description": "Searches CloudWatch Logs for entries matching a filter pattern. Use when the user asks about errors, exceptions, warnings, or application issues in logs.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "filter_pattern": {
                                "type": "string",
                                "description": "Search pattern to filter logs. Examples: ERROR, 503, timeout, OutOfMemory"
                            },
                            "log_group_name": {
                                "type": "string",
                                "description": "CloudWatch Log Group. Use /eks/boutique/pods for pod logs, /aws/eks/eks-cluster/cluster for control plane."
                            },
                            "hours_back": {
                                "type": "string",
                                "description": "Hours back to search."
                            },
                            "region": {
                                "type": "string",
                                "description": "AWS region."
                            }
                        },
                        "required": ["filter_pattern"]
                    }
                }
            }
        },
        {
            "toolSpec": {
                "name": "fetch_cloudwatch_metrics",
                "description": "Retrieves performance metrics from Prometheus. Use for CPU, memory, pod restarts, or deployment replica status.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "metric_name": {
                                "type": "string",
                                "description": "Metric: pod_cpu_utilization, pod_memory_utilization, pod_restarts, deployment_replicas_unavailable, deployment_replicas_available"
                            },
                            "namespace": {
                                "type": "string",
                                "description": "Kubernetes namespace."
                            },
                            "hours_back": {
                                "type": "string",
                                "description": "Hours of data."
                            }
                        },
                        "required": ["metric_name"]
                    }
                }
            }
        },
        {
            "toolSpec": {
                "name": "fetch_service_health",
                "description": "Checks EKS cluster health — cluster status, node groups, unhealthy deployments, crashing pods. Use for system health checks.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "cluster_name": {
                                "type": "string",
                                "description": "EKS cluster name."
                            },
                            "namespace": {
                                "type": "string",
                                "description": "Kubernetes namespace."
                            }
                        },
                        "required": []
                    }
                }
            }
        }
    ]
}

TOOL_TO_LAMBDA = {
    "fetch_cloudwatch_logs": "aiops-fetch-logs",
    "fetch_cloudwatch_metrics": "aiops-fetch-metrices",
    "fetch_service_health": "aiops-fetch-health",
}

# --- Page Config ---
st.set_page_config(
    page_title="DevOps Accademy — AIOps Assistant",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- Custom CSS ---
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=DM+Sans:wght@400;500;700&display=swap');

    .stApp {
        background-color: #0a0e14;
        color: #c5c8c6;
    }

    .main-header {
        padding: 1.5rem 0 1rem 0;
        border-bottom: 1px solid #1a1f2e;
        margin-bottom: 1.5rem;
    }
    .main-header h1 {
        font-family: 'JetBrains Mono', monospace;
        color: #22d3ee;
        font-size: 1.6rem;
        font-weight: 700;
        margin: 0;
        letter-spacing: -0.5px;
    }
    .main-header p {
        font-family: 'DM Sans', sans-serif;
        color: #5a6270;
        font-size: 0.85rem;
        margin: 0.3rem 0 0 0;
    }

    .status-bar {
        display: flex;
        align-items: center;
        gap: 0.5rem;
        padding: 0.5rem 1rem;
        background: #0d1117;
        border: 1px solid #1a1f2e;
        border-radius: 6px;
        margin-bottom: 1rem;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
    }
    .status-dot {
        width: 8px;
        height: 8px;
        background: #22d3ee;
        border-radius: 50%;
        box-shadow: 0 0 6px #22d3ee;
        animation: pulse 2s infinite;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.4; }
    }

    .status-dot-error {
        width: 8px;
        height: 8px;
        background: #ef4444;
        border-radius: 50%;
        box-shadow: 0 0 6px #ef4444;
    }

    .stChatMessage {
        background: #0d1117 !important;
        border: 1px solid #1a1f2e !important;
        border-radius: 8px !important;
        font-family: 'DM Sans', sans-serif !important;
    }

    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
        background: #111820 !important;
        border-left: 3px solid #22d3ee !important;
    }

    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
        background: #0d1117 !important;
        border-left: 3px solid #f97316 !important;
    }

    .stChatInput textarea {
        font-family: 'DM Sans', sans-serif !important;
        background: #0d1117 !important;
        color: #c5c8c6 !important;
    }

    [data-testid="stSidebar"] {
        background: #0d1117;
        border-right: 1px solid #1a1f2e;
    }

    ::-webkit-scrollbar { width: 6px; }
    ::-webkit-scrollbar-track { background: #0a0e14; }
    ::-webkit-scrollbar-thumb { background: #1a1f2e; border-radius: 3px; }

    .stButton > button {
        background: #111820 !important;
        border: 1px solid #1a1f2e !important;
        color: #8b95a5 !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.75rem !important;
        padding: 0.4rem 0.8rem !important;
        border-radius: 4px !important;
        transition: all 0.2s !important;
    }
    .stButton > button:hover {
        border-color: #22d3ee !important;
        color: #22d3ee !important;
        background: #0d1117 !important;
    }

    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


# --- Initialize Session State ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "converse_messages" not in st.session_state:
    st.session_state.converse_messages = []


# --- AWS Clients ---
@st.cache_resource
def get_bedrock_client():
    return boto3.client("bedrock-runtime", region_name=AWS_REGION)


@st.cache_resource
def get_lambda_client():
    return boto3.client("lambda", region_name=AWS_REGION)


def invoke_lambda_tool(tool_name, tool_input):
    """Invoke a Lambda function for a tool call and return the result."""
    lambda_name = TOOL_TO_LAMBDA.get(tool_name)
    if not lambda_name:
        return {"error": f"Unknown tool: {tool_name}"}

    # Convert plain dict to Bedrock Agent parameter format that Lambdas expect
    payload = {
        "parameters": [
            {"name": k, "value": str(v)} for k, v in tool_input.items()
        ]
    }

    client = get_lambda_client()
    response = client.invoke(
        FunctionName=lambda_name,
        InvocationType="RequestResponse",
        Payload=json.dumps(payload),
    )
    payload = json.loads(response["Payload"].read())

    if "body" in payload:
        if isinstance(payload["body"], str):
            return json.loads(payload["body"])
        return payload["body"]
    return payload


def invoke_agent(prompt: str, status_placeholder=None) -> str:
    """Send a message via Bedrock Converse API with tool use loop."""
    client = get_bedrock_client()

    st.session_state.converse_messages.append({
        "role": "user",
        "content": [{"text": prompt}],
    })

    try:
        max_iterations = 5
        for i in range(max_iterations):
            response = client.converse(
                modelId=MODEL_ID,
                system=[{"text": SYSTEM_PROMPT}],
                messages=st.session_state.converse_messages,
                toolConfig=TOOL_CONFIG,
            )

            assistant_message = response["output"]["message"]
            st.session_state.converse_messages.append(assistant_message)
            stop_reason = response["stopReason"]

            if stop_reason == "end_turn":
                text_parts = []
                for block in assistant_message["content"]:
                    if "text" in block:
                        text_parts.append(block["text"])
                return "\n".join(text_parts) or "No response received."

            if stop_reason == "tool_use":
                tool_results = []
                for block in assistant_message["content"]:
                    if "toolUse" in block:
                        tool_use = block["toolUse"]
                        tool_name = tool_use["name"]
                        tool_input = tool_use["input"]
                        tool_use_id = tool_use["toolUseId"]

                        if status_placeholder:
                            status_placeholder.markdown(
                                f"🔧 Calling **{tool_name}**..."
                            )

                        try:
                            result = invoke_lambda_tool(tool_name, tool_input)
                            tool_results.append({
                                "toolResult": {
                                    "toolUseId": tool_use_id,
                                    "content": [{"json": result}],
                                }
                            })
                        except Exception as e:
                            tool_results.append({
                                "toolResult": {
                                    "toolUseId": tool_use_id,
                                    "content": [{"text": f"Error: {str(e)}"}],
                                    "status": "error",
                                }
                            })

                st.session_state.converse_messages.append({
                    "role": "user",
                    "content": tool_results,
                })
            else:
                text_parts = []
                for block in assistant_message["content"]:
                    if "text" in block:
                        text_parts.append(block["text"])
                return "\n".join(text_parts) or "Unexpected stop reason."

        return "Reached maximum tool iterations. Please try a simpler query."

    except Exception as e:
        return f"⚠️ Error: {str(e)}"


# --- Header ---
st.markdown("""
<div class="main-header">
    <h1>⚡ DevOps Accademy</h1>
    <p>AIOps Assistant — Root Cause Analysis Engine</p>
</div>
""", unsafe_allow_html=True)


# --- Status Bar ---
st.markdown(f"""
<div class="status-bar">
    <div class="status-dot"></div>
    <span style="color: #22d3ee;">ONLINE</span>
    <span style="color: #2a3040;">|</span>
    <span style="color: #5a6270;">Model: {MODEL_ID.split(".")[-1][:20]}</span>
    <span style="color: #2a3040;">|</span>
    <span style="color: #5a6270;">Region: {AWS_REGION}</span>
    <span style="color: #2a3040;">|</span>
    <span style="color: #5a6270;">Mode: Converse API</span>
</div>
""", unsafe_allow_html=True)


# --- Quick Actions ---
col1, col2, col3, col4 = st.columns(4)
with col1:
    if st.button("🔴 Check 503 errors"):
        st.session_state.quick_action = "Why are we seeing 503 errors in the last hour?"
with col2:
    if st.button("📊 CPU & Memory"):
        st.session_state.quick_action = "Check CPU and memory utilization across all services"
with col3:
    if st.button("🏥 Cluster health"):
        st.session_state.quick_action = "Is the EKS cluster healthy? Check nodes, deployments, and pods"
with col4:
    if st.button("🔍 Recent errors"):
        st.session_state.quick_action = "What are the most frequent errors in the last hour?"

st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)


# --- Chat History ---
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# --- Handle Quick Actions ---
quick_action = st.session_state.pop("quick_action", None)


# --- Chat Input ---
user_input = st.chat_input("Describe the issue... e.g. 'Why is the API slow?'")

prompt = quick_action or user_input

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        status_placeholder = st.empty()
        status_placeholder.markdown("🔍 Investigating...")
        response = invoke_agent(prompt, status_placeholder)
        status_placeholder.empty()
        st.markdown(response)

    st.session_state.messages.append({"role": "assistant", "content": response})


# --- Sidebar ---
with st.sidebar:
    st.markdown("""
    <div style="font-family: 'JetBrains Mono', monospace; padding: 1rem 0;">
        <h3 style="color: #22d3ee; font-size: 1rem;">⚡ DevOps Accademy</h3>
        <p style="color: #5a6270; font-size: 0.8rem;">AIOps Assistant v2.0 — Converse API</p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("**Tools Available:**")
    st.markdown("- 📋 `fetch_cloudwatch_logs` — CloudWatch Logs")
    st.markdown("- 📊 `fetch_cloudwatch_metrics` — Prometheus Metrics")
    st.markdown("- 🏥 `fetch_service_health` — EKS Health")

    st.markdown("---")
    st.markdown("**Sample Questions:**")
    st.markdown("""
    - Why are we seeing 503 errors?
    - Is CPU usage high?
    - Check pod restarts
    - Are all services healthy?
    - What errors happened in the last 2 hours?
    - Is there a memory leak?
    """)

    st.markdown("---")
    if st.button("🔄 New Session"):
        st.session_state.messages = []
        st.session_state.converse_messages = []
        st.rerun()
