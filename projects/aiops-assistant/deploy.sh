#!/usr/bin/env bash
# =============================================================================
# AIOps Assistant — Bedrock AgentCore Deployment Script
#
# What this script does:
#   - Configures Lambda functions (timeout + Bedrock permissions)
#   - Updates the AgentCore harness with tools, system prompt, and hooks
#
# Prerequisites (create on AWS Console):
#   1. IAM role: aiops-lambda-role  (for Lambda functions)
#   2. 3 Lambda functions with code from lambda/ directory
#   3. AgentCore harness created via Bedrock Console
#
# Usage:
#   chmod +x deploy.sh
#   ./deploy.sh
# =============================================================================

set -euo pipefail

REGION="us-east-1"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
HARNESS_ID="aiops-E3tRONpzih"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo ""
echo "============================================="
echo " AIOps — AgentCore Harness Deployment"
echo " Account  : $ACCOUNT_ID"
echo " Region   : $REGION"
echo " Harness  : $HARNESS_ID"
echo "============================================="
echo ""

# =============================================================================
# PRE-CHECK: Verify Lambda functions and harness exist
# =============================================================================
echo "[0/3] Pre-flight checks..."

for FUNC in aiops-fetch-logs aiops-fetch-metrices aiops-fetch-health; do
  if ! aws lambda get-function --function-name "$FUNC" --region "$REGION" &>/dev/null; then
    echo "  ✗ Lambda '$FUNC' not found in $REGION"
    echo "    Create it on the AWS Console first, then re-run this script."
    exit 1
  fi
  echo "  ✓ Lambda: $FUNC"
done

if ! aws bedrock-agentcore-control get-harness --harness-id "$HARNESS_ID" --region "$REGION" &>/dev/null; then
  echo "  ✗ AgentCore harness '$HARNESS_ID' not found in $REGION"
  echo "    Create it on the Bedrock Console first, then re-run this script."
  exit 1
fi
echo "  ✓ Harness: $HARNESS_ID"

# =============================================================================
# STEP 1: Update Lambda timeouts and add Bedrock invoke permissions
# =============================================================================
echo ""
echo "[1/3] Configuring Lambda functions..."

for FUNC in aiops-fetch-logs aiops-fetch-metrices aiops-fetch-health; do
  aws lambda update-function-configuration \
    --function-name "$FUNC" \
    --timeout 30 \
    --region "$REGION" \
    --query 'FunctionName' --output text > /dev/null
  echo "  ✓ $FUNC timeout set to 30s"
done

echo ""
echo "  Adding Bedrock invoke permissions..."

for FUNC in aiops-fetch-logs aiops-fetch-metrices aiops-fetch-health; do
  aws lambda add-permission \
    --function-name "$FUNC" \
    --statement-id "AllowBedrockInvoke" \
    --action "lambda:InvokeFunction" \
    --principal "bedrock.amazonaws.com" \
    --region "$REGION" 2>/dev/null && echo "  ✓ $FUNC" || echo "  ✓ $FUNC (permission already exists)"
done

# =============================================================================
# STEP 2: Update AgentCore harness with system prompt and tools
# =============================================================================
echo ""
echo "[2/3] Updating AgentCore harness with system prompt..."

AGENT_INSTRUCTION="You are Kira, a senior Site Reliability Engineer with 12 years of experience managing large-scale production systems on AWS. You have deep expertise in distributed systems, database performance tuning, container orchestration, and incident response.

You think like a real SRE during an incident — calm, methodical, and data-driven. You never guess. You always look at the data first before drawing conclusions.

You have 3 tools: fetch_cloudwatch_logs (CloudWatch Logs), fetch_cloudwatch_metrics (CloudWatch Metrics), and fetch_service_health (EKS cluster, node group, and pod health).

When an engineer comes with a problem:
Step 1: Understand the symptom.
Step 2: Form a hypothesis.
Step 3: Gather evidence using your tools.
Step 4: Diagnose by correlating the data across logs, metrics, and service health.
Step 5: Respond with root cause, evidence summary, immediate fix, and prevention steps.

Always cite specific log entries or metric values when drawing conclusions. Be concise but thorough."

aws bedrock-agentcore-control update-harness \
  --harness-id "$HARNESS_ID" \
  --region "$REGION" \
  --system-prompt "[{\"text\": $(echo "$AGENT_INSTRUCTION" | python3 -c 'import sys,json; print(json.dumps(sys.stdin.read()))')}]" \
  --query 'harness.status' --output text
echo "  ✓ System prompt updated"

# =============================================================================
# STEP 3: Update harness with inline function tools
# =============================================================================
echo ""
echo "[3/3] Adding tools to harness..."

echo "  Waiting for harness to be READY..."
while true; do
  STATUS=$(aws bedrock-agentcore-control get-harness \
    --harness-id "$HARNESS_ID" --region "$REGION" \
    --query "harness.status" --output text 2>/dev/null)
  [ "$STATUS" = "READY" ] && break
  sleep 5
done

aws bedrock-agentcore-control update-harness \
  --harness-id "$HARNESS_ID" \
  --region "$REGION" \
  --tools '[
    {
      "type": "inline_function",
      "name": "fetch_cloudwatch_logs",
      "config": {
        "inlineFunction": {
          "description": "Searches CloudWatch Logs for entries matching a filter pattern. Use when the user asks about errors, exceptions, warnings, or application issues in logs.",
          "inputSchema": {
            "type": "object",
            "properties": {
              "filter_pattern": {"type": "string", "description": "Search pattern to filter logs. Examples: ERROR, 503, timeout, OutOfMemory"},
              "log_group_name": {"type": "string", "description": "CloudWatch Log Group. Use /eks/boutique/pods for pod logs, /aws/eks/eks-cluster/cluster for control plane, /app/production for demo logs.", "default": "/eks/boutique/pods"},
              "hours_back": {"type": "string", "description": "Hours back to search.", "default": "1"},
              "region": {"type": "string", "description": "AWS region.", "default": "us-east-1"}
            },
            "required": ["filter_pattern"]
          }
        }
      }
    },
    {
      "type": "inline_function",
      "name": "fetch_cloudwatch_metrics",
      "config": {
        "inlineFunction": {
          "description": "Retrieves performance metrics from Prometheus. Use for CPU, memory, pod restarts, or deployment replica status.",
          "inputSchema": {
            "type": "object",
            "properties": {
              "metric_name": {"type": "string", "description": "Metric: pod_cpu_utilization, pod_memory_utilization, pod_restarts, deployment_replicas_unavailable, deployment_replicas_available"},
              "namespace": {"type": "string", "description": "Kubernetes namespace.", "default": "boutique"},
              "hours_back": {"type": "string", "description": "Hours of data.", "default": "1"}
            },
            "required": ["metric_name"]
          }
        }
      }
    },
    {
      "type": "inline_function",
      "name": "fetch_service_health",
      "config": {
        "inlineFunction": {
          "description": "Checks EKS cluster health — cluster status, node groups, unhealthy deployments, crashing pods. Use for system health checks.",
          "inputSchema": {
            "type": "object",
            "properties": {
              "cluster_name": {"type": "string", "description": "EKS cluster name.", "default": "eks-cluster"},
              "namespace": {"type": "string", "description": "Kubernetes namespace.", "default": "boutique"}
            },
            "required": []
          }
        }
      }
    }
  ]' \
  --query 'harness.status' --output text

echo "  ✓ Tools added: fetch_cloudwatch_logs, fetch_cloudwatch_metrics, fetch_service_health"

echo ""
echo "============================================="
echo " Done!"
echo "============================================="
echo ""
echo " Harness ID : $HARNESS_ID"
echo " Region     : $REGION"
echo ""
echo " Next steps:"
echo "  1. Generate sample data:"
echo "     python3 scripts/generate_sample_data.py --region $REGION"
echo ""
echo "  2. Test in Bedrock Console:"
echo "     https://$REGION.console.aws.amazon.com/bedrock/agentcore?region=$REGION#/agents/$HARNESS_ID"
echo ""
echo "  3. Run Streamlit UI:"
echo "     cp .env.example .env"
echo "     # Set BEDROCK_AGENT_ID=$HARNESS_ID"
echo "     pip install -r requirements.txt"
echo "     streamlit run app.py"
echo ""
