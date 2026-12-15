# Monitoring and Alerting Configuration
This folder contains the configuration for Prometheus, Grafana, and Alertmanager with Gmail email notifications.

## Files

- prometheus-stack-values.yaml - Helm values for kube-prometheus-stack with Alertmanager + Gmail configuration
- apply-monitoring.sh - Script to deploy/update the monitoring stack

## Quick Setup

### Deploy Monitoring Stack with Alerting

cd /home/vishal/Desktop/boutique_project/Infrastructure/monitoring

# Add Prometheus Helm repo
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

# Install or upgrade the monitoring stack
helm upgrade --install kube-prometheus-stack \
  prometheus-community/kube-prometheus-stack \
  -n monitoring \
  --create-namespace \
  -f prometheus-stack-values.yaml

### Update Email Configuration
Edit `prometheus-stack-values.yaml` and update:
- `smtp_auth_username`: Your Gmail address
- `smtp_auth_password`: Your Gmail App Password
- `to`: Recipient email address

Then apply:

helm upgrade kube-prometheus-stack \
  prometheus-community/kube-prometheus-stack \
  -n monitoring \
  -f prometheus-stack-values.yaml

## Alert Rules (Alternative Method)

Alert rules are also available as a standalone manifest:

kubectl apply -f ../../gitops/k8s/monitoring-alerts.yml

## Access Dashboards

### Prometheus
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090

Open: http://localhost:9090

### Alertmanager
kubectl port-forward -n monitoring svc/kube-prometheus-stack-alertmanager 9093:9093

Open: http://localhost:9093

### Grafana
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80

Open: http://localhost:3000
- Username: admin
- Password: 
`kubectl get secret -n monitoring kube-prometheus-stack-grafana -o jsonpath="{.data.admin-password}" | base64 --decode`

## Gmail App Password Setup

1. Go to https://myaccount.google.com/security
2. Enable 2-Step Verification
3. Go to https://myaccount.google.com/apppasswords
4. Generate an App Password for "Mail"
5. Copy the 16-character password
6. Update `prometheus-stack-values.yaml` with the password

## Commands to Trigger Alerts
Run any of the following commands to generate alerts. Each command targets a specific alert rule. After running a command, wait for the specified time, then check your Gmail inbox and Alertmanager UI for the alert notification.

### 1. PodNotRunning (Critical) — Deploy a broken image
This creates a pod with a non-existent image, so it stays stuck in `ErrImagePull`/`ImagePullBackOff` state (not "Running"). Alert fires after 2 minutes.

kubectl run broken-pod --image=nginx:doesnotexist --namespace=boutique

Cleanup:
kubectl delete pod broken-pod -n boutique

### 2. PodCrashLooping (Critical) — Deploy a pod that keeps crashing
This creates a pod that exits immediately on start, causing repeated restarts (`CrashLoopBackOff`). Alert fires after 1-2 minutes

kubectl run crasher --image=busybox --namespace=boutique --restart=Always -- /bin/sh -c "exit 1"

Cleanup:
kubectl delete pod crasher -n boutique

### 3. HighMemoryUsage (Warning) — Stress-test memory
This creates a pod with a 128Mi memory limit and consumes 120Mi inside it, pushing usage above 80%. Alert fires after **2 minutes**.

kubectl run mem-stress --image=polinux/stress --namespace=boutique \
  --limits="memory=128Mi" \
  --command -- stress --vm 1 --vm-bytes 120M --timeout 300s

Cleanup:
kubectl delete pod mem-stress -n boutique

### 4. HighCPUUsage (Warning) — Stress-test CPU
This creates a pod with a 200m CPU limit and burns 2 CPU cores, exceeding the 80% threshold. Alert fires after **2 minutes**.

kubectl run cpu-stress --image=polinux/stress --namespace=boutique \
  --limits="cpu=200m" \
  --command -- stress --cpu 2 --timeout 300s

Cleanup:
kubectl delete pod cpu-stress -n boutique

### 5. DeploymentReplicasMismatch (Warning) — Scale beyond cluster capacity
This scales the gateway deployment to 10 replicas. If the cluster can't schedule all of them, desired vs. available will mismatch. Alert fires after **5 minutes**.

kubectl scale deployment gateway --replicas=10 -n boutique

Cleanup:
kubectl scale deployment gateway --replicas=1 -n boutique

### 6. ServiceHasNoEndpoints (Critical) — Remove all pods behind a service
This scales the auth deployment to 0, so the auth service has no backing endpoints. Alert fires after **2 minutes**.

kubectl scale deployment auth --replicas=0 -n boutique

Cleanup:
kubectl scale deployment auth --replicas=1 -n boutique

### 7. PostgreSQLDown (Critical) — Stop the database
This scales the PostgreSQL StatefulSet to 0, simulating a database outage. Alert fires after **1 minute**.

kubectl scale statefulset boutique-postgres --replicas=0 -n boutique

Cleanup:
kubectl scale statefulset boutique-postgres --replicas=1 -n boutique

### Verify Alerts Are Firing
After running any command above, use these to confirm the alert was generated:

# Port-forward Prometheus and check alerts page
kubectl port-forward svc/kube-prometheus-stack-prometheus 9090:9090 -n monitoring &

# Open: http://localhost:9090/alerts

# Port-forward Alertmanager and check active alerts
kubectl port-forward svc/kube-prometheus-stack-alertmanager 9093:9093 -n monitoring &

# Open: http://localhost:9093/#/alerts


Gmail notifications will arrive at the configured email address. Critical alerts fire fastest (1-2 min), warning alerts take slightly longer (2-5 min).

## Configured Alerts
| Alert Name | Severity | Trigger | Wait Time |
|-----------|----------|---------|-----------|
| PodNotRunning | Critical | Pod not in Running state | 2 min |
| PodCrashLooping | Critical | Pod restarts > 0 in 5min | 1 min |
| HighMemoryUsage | Warning | Memory > 80% | 2 min |
| HighCPUUsage | Warning | CPU > 80% | 2 min |
| DeploymentReplicasMismatch | Warning | Replicas mismatch | 5 min |
| ServiceHasNoEndpoints | Critical | No endpoints | 2 min |
| PostgreSQLDown | Critical | DB not responding | 1 min |

## Troubleshooting

### Check Alertmanager logs
kubectl logs -n monitoring alertmanager-kube-prometheus-stack-alertmanager-0


### Check Prometheus configuration
kubectl get prometheusrules -n monitoring

### Verify email configuration
kubectl get secret -n monitoring alertmanager-kube-prometheus-stack-alertmanager \
  -o jsonpath='{.data.alertmanager\.yaml}' | base64 -d


## Uninstall
helm uninstall kube-prometheus-stack -n monitoring
kubectl delete namespace monitoring

