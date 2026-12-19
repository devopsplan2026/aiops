Step: 1

>> go to boutique-microservices folder and run the docker compose file.

docker compose up --build

docker compose down

Step 2

Create a infrastructure with the help of terraform.

# Basic Flow
terraform init
terrafom plan
terraform validate
terraform apply

# Terraform Upgrade
terraform init -upgrade

# Upgrade and reconfigure the backend (e.g. if you changed backend settings)
terraform init -upgrade -reconfigure

# Upgrade and migrate existing state to a new backend
terraform init -upgrade -migrate-state

Step: 3

aws eks update-kubeconfig --region us-east-1 --name eks-cluster

Go to gitops folder and change account ID with your aws account id from all images.

kubectl apply -k gitops/

Step: 4

go to github and create repo env variable's

AWS_ACCESS_KEY_ID

AWS_ACCOUNT_ID

AWS_SECRET_ACCESS_KEY

AWS_REGION

GITHUBB_TOKEN

Now go to vs code and push your code.

Step: 5

kubectl get nodes
kubectl get pods
kubectl get ns
kubectl get ns argocd
kubectl get ns boutique
kubectl get ns monitoring

Step:6

now we run argocd:

kubectl port-forward svc/argocd-server -n argocd 8080:80

get password of argocd:

kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo

Default Grafana credentials for kube-prometheus-stack are typically:
- Username: admin
- Password: 

kubectl get secret -n monitoring kube-prometheus-stack-grafana -o jsonpath="{.data.admin-password}" | base64 --decode

Empty-commit command:

git commit --allow-empty -m "ci: trigger workflow" 
git push

******************************

For Application:
kubectl get pods -n boutique
kubectl port-forward -n boutique deploy/frontend 3000:80

For ArgoCD:
kubectl port-forward svc/argocd-server -n argocd 8080:80

For Monitoring
kubectl get svc -n monitoring
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3001:80

Grafana Password:
kubectl get secret -n monitoring kube-prometheus-stack-grafana \
  -o jsonpath="{.data.admin-password}" | base64 -d; echo

Expexted: prom-operator

-----

cd boutique

mkdir loki && cd loki

nano gp3-csi.yml

apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: gp3-csi
provisioner: ebs.csi.aws.com
parameters:
  type: gp3
  fsType: ext4
reclaimPolicy: Retain
volumeBindingMode: WaitForFirstConsumer
allowVolumeExpansion: true

Run:
kubectl apply -f gp3-csi.yml

kubectl get storageclass 

kubectl create namespace logging

helm repo add grafana-community https://grafana-community.github.io/helm-charts

helm repo update grafana-community

helm search repo grafana-community/loki --versions

cd loki
nano values.yaml

deploymentMode: SingleBinary
loki:
  commonConfig:
    replication_factor: 1

  schemaConfig:
    configs:
      - from: "2024-04-01"
        store: tsdb
        object_store: filesystem
        schema: v13
        index:
          prefix: loki_index_
          period: 24h

  storage:
    type: filesystem

  limits_config:
    allow_structured_metadata: true

singleBinary:
  replicas: 1
  persistence:
    enabled: true
    storageClass: gp3-csi
    accessModes:
      - ReadWriteOnce
    size: 10Gi

backend:
  replicas: 0
read:
  replicas: 0
write:
  replicas: 0
ingester:
  replicas: 0
querier:
  replicas: 0
queryFrontend:
  replicas: 0
queryScheduler:
  replicas: 0
distributor:
  replicas: 0
compactor:
  replicas: 0
indexGateway:
  replicas: 0
bloomPlanner:
  replicas: 0
bloomBuilder:
  replicas: 0
bloomGateway:
  replicas: 0

chunksCache:
  enabled: false

resultsCache:
  enabled: false


helm upgrade --install loki grafana-community/loki \
  --version 22.1.0 \
  --namespace logging \
  -f values.yaml \
  --wait \
  --timeout 10m


kubectl get pods,pvc,svc -n logging


## Install grafana alloy

helm repo add grafana https://grafana.github.io/helm-charts && helm repo update


cat > alloy-values.yaml <<'EOF'
alloy:
  mounts:
    varlog: true

  configMap:
    content: |
      logging {
        level  = "info"
        format = "logfmt"
      }

      discovery.kubernetes "pods" {
        role = "pod"
      }

      discovery.relabel "pod_logs" {
        targets = discovery.kubernetes.pods.targets

        rule {
          source_labels = ["__meta_kubernetes_pod_uid", "__meta_kubernetes_pod_container_name"]
          separator     = "/"
          target_label  = "__path__"
          replacement   = "/var/log/pods/*$1/*.log"
        }

        rule {
          source_labels = ["__meta_kubernetes_namespace"]
          target_label  = "namespace"
        }

        rule {
          source_labels = ["__meta_kubernetes_pod_name"]
          target_label  = "pod"
        }

        rule {
          source_labels = ["__meta_kubernetes_pod_container_name"]
          target_label  = "container"
        }
      }

      local.file_match "pod_logs" {
        path_targets = discovery.relabel.pod_logs.output
      }

      loki.source.file "pod_logs" {
        targets    = local.file_match.pod_logs.targets
        forward_to = [loki.write.endpoint.receiver]
      }

      loki.write "endpoint" {
        endpoint {
          url       = "http://loki-gateway.logging.svc.cluster.local/loki/api/v1/push"
          tenant_id = "demo"
        }
      }

controller:
  type: daemonset
EOF

helm template alloy grafana/alloy \
  --version 1.17.0 \
  --namespace logging \
  -f alloy-values.yaml > alloy-rendered.yaml

## installation

helm upgrade --install alloy grafana/alloy \
  --version 1.17.0 \
  --namespace logging \
  -f alloy-values.yaml


kubectl get pods -n logging -o wide

kubectl logs -n logging loki-0 -c loki --tail=30

kubectl port-forward -n logging svc/loki-gateway 3100:80

Run in terminal and check loki logs connection status:
curl -H "X-Scope-OrgID: demo" http://localhost:3100/loki/api/v1/labels

Browser opne: loki has not own dashboard. if you want to check logs then you can attach the loki with grafana.

Loki url in grafana: 
http://loki-gateway.logging.svc.cluster.local/

Now opne the grafana add connection and loki choose:

url:
http://loki-gateway.logging.svc.cluster.local/

2. Dowe HTTP headers expand करो और Add header करो:
Header:
X-Scope-OrgID

Value:
demo

3. Authentication: 
No Authentication 

4. Save & test


Explore >>, data source >> Loki >> query : 

1. All Boutique Application Logs:
{namespace="boutique"}

2. Only Frontend Logs: 
{namespace="boutique", container="frontend"}


3. Backend service Logs:
{namespace="boutique", container=~".*backend.*"}


4. Error Logs [जिन logs में ERROR शब्द है।]
{namespace="boutique"} |= "ERROR"


5. Warning Logs [Warning messages filter करने के लिए।]
{namespace="boutique"} |= "WARN"


6. HTTP 500 Errors
{namespace="boutique"} |~ "500|Internal Server Error"


7. HTTP 404 Errors
{namespace="boutique"} |= "404"


8. Exception and Failed Requests
{namespace="boutique"} |~ "(?i)exception|failed|failure"


9. Logs by Pod [किसी भी pod के logs देखने के लिए।]
{namespace="boutique", pod=~".+"}


10. Recent Error Logs (Last 5 Minutes)
sum(count_over_time({namespace="boutique"} |= "ERROR" [5m]))


------

##### Jaeger


mkdir Jaeger && cd Jaeger

nano jaeger.yaml

apiVersion: apps/v1
kind: Deployment
metadata:
  name: jaeger
  namespace: boutique
spec:
  replicas: 1
  selector:
    matchLabels:
      app: jaeger
  template:
    metadata:
      labels:
        app: jaeger
    spec:
      containers:
        - name: jaeger
          image: jaegertracing/jaeger:latest
          ports:
            - containerPort: 16686
            - containerPort: 4317
            - containerPort: 4318
---
apiVersion: v1
kind: Service
metadata:
  name: jaeger
  namespace: boutique
spec:
  type: ClusterIP
  selector:
    app: jaeger
  ports:
    - name: ui
      port: 16686
      targetPort: 16686
    - name: otlp-grpc
      port: 4317
      targetPort: 4317
    - name: otlp-http
      port: 4318
      targetPort: 4318

Apply:
kubectl apply -f jaeger.yaml

Status check:
kubectl get pods,svc -n boutique -l app=jaeger

Jaeger UI access:
kubectl port-forward svc/jaeger 16686:16686 -n boutique


kubectl get deployment,pods,svc -n boutique | grep jaeger


Alloy-values.yaml:

kubectl get configmap alloy -n logging -o yaml

Replace with that file alloy-value.yaml:


alloy:
  extraPorts:
    - name: otlp-grpc
      port: 4317
      targetPort: 4317
      protocol: TCP
    - name: otlp-http
      port: 4318
      targetPort: 4318
      protocol: TCP

  configMap:
    create: true
    content: |
      logging {
        level  = "info"
        format = "logfmt"
      }

      discovery.kubernetes "pods" {
        role = "pod"
      }

      discovery.relabel "pod_logs" {
        targets = discovery.kubernetes.pods.targets

        rule {
          source_labels = ["__meta_kubernetes_pod_uid", "__meta_kubernetes_pod_container_name"]
          separator     = "/"
          target_label  = "__path__"
          replacement   = "/var/log/pods/*$1/*.log"
        }

        rule {
          source_labels = ["__meta_kubernetes_namespace"]
          target_label  = "namespace"
        }

        rule {
          source_labels = ["__meta_kubernetes_pod_name"]
          target_label  = "pod"
        }

        rule {
          source_labels = ["__meta_kubernetes_pod_container_name"]
          target_label  = "container"
        }
      }

      local.file_match "pod_logs" {
        path_targets = discovery.relabel.pod_logs.output
      }

      loki.source.file "pod_logs" {
        targets    = local.file_match.pod_logs.targets
        forward_to = [loki.write.endpoint.receiver]
      }

      loki.write "endpoint" {
        endpoint {
          url       = "http://loki-gateway.logging.svc.cluster.local/loki/api/v1/push"
          tenant_id = "demo"
        }
      }

      otelcol.receiver.otlp "default" {
        grpc {
          endpoint = "0.0.0.0:4317"
        }

        http {
          endpoint = "0.0.0.0:4318"
        }

        output {
          traces = [otelcol.exporter.otlp.jaeger.input]
        }
      }

      otelcol.exporter.otlp "jaeger" {
        client {
          endpoint = "jaeger.boutique.svc.cluster.local:4317"

          tls {
            insecure = true
          }
        }
      }

  mounts:
    varlog: true

controller:
  type: daemonset



helm upgrade alloy grafana/alloy \
  --version 1.17.0 \
  -n logging \
  -f alloy-values.yaml


  kubectl rollout status daemonset/alloy -n logging


  Now let's verify the OTLP receiver ports and Alloy Service.

  kubectl get svc alloy -n logging

  Perfect! Alloy is now ready to receive traces:
- 4317 — OTLP gRPC
- 4318 — OTLP HTTP
- 12345 — Alloy UI/metrics


## Next: Automatic instrumentation of Boutique Gateway

cd ../boutique-microservices/backend/services/gateway

npm install @opentelemetry/auto-instrumentations-node @opentelemetry/sdk-node

Update the Gateway Dockerfile

Find the final line:

CMD ["node", "dist/index.js"]

Replace it with:

CMD ["node", "--require", "@opentelemetry/auto-instrumentations-node/register", "dist/index.js"]

Now deployment side need to make changes:
Add OpenTelemetry environment variables.

nano ~/Desktop/boutique_project/gitops/k8s/backend/gateway.yml

Inside the existing env: section, after USERS_SERVICE_URL, add:

now push that code on github and update the image after that:

kubectl rollout status deployment/gateway -n boutique

kubectl get pods -n boutique -l app=gateway -o wide

kubectl port-forward -n boutique svc/gateway 3001:3001

Another terminal :

curl -i http://localhost:3001

Now : Open Jaeger at http://localhost:16686


## Now Auth Service

cd ~/Desktop/boutique_project/boutique-microservices/backend/services/auth 


Step 1 — Auth instrumentation setup

npm install @opentelemetry/auto-instrumentations-node @opentelemetry/sdk-node

sed -i 's/CMD \["node", "dist\/index.js"\]/CMD ["node", "--require", "@opentelemetry\/auto-instrumentations-node\/register", "dist\/index.js"]/' Dockerfile

or 

In docker file find: 
CMD ["node", "dist/index.js"]

Replace with :

CMD ["node", "--require", "@opentelemetry/auto-instrumentations-node/register", "dist/index.js"]


Step 2 — Auth GitOps configuration
Now Auth Deployment YAML open:

Here existing env: section inside you can add variable:

            - name: OTEL_SERVICE_NAME
              value: "auth"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://alloy.logging.svc.cluster.local:4317"
            - name: OTEL_EXPORTER_OTLP_PROTOCOL
              value: "grpc"
            - name: OTEL_TRACES_EXPORTER
              value: "otlp"
            - name: OTEL_METRICS_EXPORTER
              value: "none"
            - name: OTEL_LOGS_EXPORTER
              value: "none"


## Now - Product Service

Run:
npm install @opentelemetry/auto-instrumentations-node@0.84.1 @opentelemetry/sdk-node@0.302.0

Update Dockerfiles:
Find: 
CMD ["node", "dist/index.js"]

Replace:
CMD ["node", "--require", "@opentelemetry/auto-instrumentations-node/register", "src/index.js"]

## Now - Order Service

Run:
npm install @opentelemetry/auto-instrumentations-node@0.84.1 @opentelemetry/sdk-node@0.302.0

Update Dockerfiles:
Find: 
CMD ["node", "dist/server.js"]

Replace:
CMD ["node", "--require", "@opentelemetry/auto-instrumentations-node/register", "src/server.js"]


## Now - Orders

Run:
npm install @opentelemetry/auto-instrumentations-node@0.84.1 @opentelemetry/sdk-node@0.302.0

Update Dockerfiles:
Find: 
CMD ["node", "dist/index.js"]

Replace:
CMD ["node", "--require", "@opentelemetry/auto-instrumentations-node/register", "src/index.js"]


## Now - User Service

Run:
npm install @opentelemetry/auto-instrumentations-node@0.84.1 @opentelemetry/sdk-node@0.302.0

Update Dockerfiles:
Find: 
CMD ["node", "dist/index.js"]

Replace:
CMD ["node", "--require", "@opentelemetry/auto-instrumentations-node/register", "src/index.js"]


## Now we are updating k8s / backend deployment file


Step 1: Add OTEL variables
हर YAML file में container के env: section के अंत में संबंधित block add करें।

1. product-service.yml
            - name: OTEL_SERVICE_NAME
              value: "product-service"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://alloy.logging.svc.cluster.local:4317"
            - name: OTEL_EXPORTER_OTLP_PROTOCOL
              value: "grpc"
            - name: OTEL_TRACES_EXPORTER
              value: "otlp"
            - name: OTEL_METRICS_EXPORTER
              value: "none"
            - name: OTEL_LOGS_EXPORTER
              value: "none"


2. order-service.yml
            - name: OTEL_SERVICE_NAME
              value: "order-service"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://alloy.logging.svc.cluster.local:4317"
            - name: OTEL_EXPORTER_OTLP_PROTOCOL
              value: "grpc"
            - name: OTEL_TRACES_EXPORTER
              value: "otlp"
            - name: OTEL_METRICS_EXPORTER
              value: "none"
            - name: OTEL_LOGS_EXPORTER
              value: "none"


3. orders.yml
            - name: OTEL_SERVICE_NAME
              value: "orders"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://alloy.logging.svc.cluster.local:4317"
            - name: OTEL_EXPORTER_OTLP_PROTOCOL
              value: "grpc"
            - name: OTEL_TRACES_EXPORTER
              value: "otlp"
            - name: OTEL_METRICS_EXPORTER
              value: "none"
            - name: OTEL_LOGS_EXPORTER
              value: "none"


4. user-service.yml
            - name: OTEL_SERVICE_NAME
              value: "user-service"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://alloy.logging.svc.cluster.local:4317"
            - name: OTEL_EXPORTER_OTLP_PROTOCOL
              value: "grpc"
            - name: OTEL_TRACES_EXPORTER
              value: "otlp"
            - name: OTEL_METRICS_EXPORTER
              value: "none"
            - name: OTEL_LOGS_EXPORTER
              value: "none"


Add each block at the end of its Deployment container's env list, before the Service definition (---).



Now push your code and update the image.

now 

kubectl port-forward -n boutique svc/jaeger 16686:16686

curl -i http://localhost:16686/




kubectl port-forward svc/argocd-server -n argocd 8080:443

Password:

kubectl get secret argocd-initial-admin-secret \
  -n argocd \
  -o jsonpath="{.data.password}" | base64 -d
echo



Monitoring Alert manager:

Step 1 — verify 

kubectl get pods -n monitoring

kubectl get svc -n monitoring

kubectl get prometheusrules -A

kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090

Open the prometheus and run that quaries:

kube_pod_info{namespace="boutique"}

container_memory_usage_bytes{namespace="boutique"}

rate(container_cpu_usage_seconds_total{namespace="boutique"}[5m])

CPU:
rate(container_cpu_usage_seconds_total{namespace="boutique", container!="", image!=""}[5m])

Memory:
container_memory_working_set_bytes{namespace="boutique", container!="", image!=""}


Now check prometheus alert page. alert should be  visible.

Now we are creating slack channel:

Step : 1
Open slack  >> create channel (boutique-alerts)

Step 2 — Incoming Webhook enable करो
1. Open Slack API Apps 
2. Click on Stater app.
4. App name रखो: Boutique Alertmanager
5. Slack workspace select : self learning >> create and install
6. App में Incoming Webhooks खोलो और Enable करो।
7. Add New Webhook to Workspace पर click करो।
8. #boutique-alerts channel select करके Allow करो
8. There Webhook URL has showing.

Now test test the configureation:

Step 1:
read -rsp "Paste Slack Webhook URL: " SLACK_WEBHOOK_URL
echo

Paste the webhook url

Step 2 — Verify करो कि URL save हुआ है

if [ -n "$SLACK_WEBHOOK_URL" ]; then
  echo "Webhook URL successfully loaded"
else
  echo "Webhook URL is empty"
fi

Step 3 — Slack पर test message भेजो

curl -sS -X POST \
  -H "Content-type: application/json" \
  --data '{"text":"Hello! Boutique Alertmanager test notification is working."}' \
  "$SLACK_WEBHOOK_URL"

  Step 4 : go to slack channel and check message is there?

Now we are create Kubernetes Secret:

Step : 1
kubectl create secret generic slack-webhook \
  --from-literal=url="$SLACK_WEBHOOK_URL" \
  -n boutique

  Step 2 — Secret verify करो:

  kubectl get secret slack-webhook -n boutique

******************

Now we are creating : 

nano slack-alertmanager.yaml

apiVersion: monitoring.coreos.com/v1alpha1
kind: AlertmanagerConfig

metadata:
  name: boutique-slack
  namespace: boutique

spec:
  route:
    receiver: slack-boutique
    groupBy:
      - alertname
      - namespace
    groupWait: 30s
    groupInterval: 5m
    repeatInterval: 4h
    matchers:
      - name: namespace
        value: boutique
        matchType: "="

  receivers:
    - name: slack-boutique
      slackConfigs:
        - apiURL:
            name: slack-webhook
            key: url
          channel: "#boutique-alerts"
          sendResolved: true
          title: '🚨 {{ .CommonLabels.alertname }}'
          text: |
            *Status:* {{ .Status }}
            *Severity:* {{ .CommonLabels.severity }}
            *Namespace:* {{ .CommonLabels.namespace }}

            {{ range .Alerts }}
            *Alert:* {{ .Labels.alertname }}
            *Summary:* {{ .Annotations.summary }}
            *Description:* {{ .Annotations.description }}
            {{ end }}


Run:

kubectl apply --dry-run=server -f slack-alertmanager.yaml

kubectl apply -f slack-alertmanager.yaml

kubectl get alertmanagerconfig -n boutique

kubectl describe alertmanagerconfig boutique-slack -n boutique


kubectl port-forward svc/kube-prometheus-stack-alertmanager 9093:9093 -n monitoring


Step 1. Test Pod create करो

kubectl run demo-crashloop \
  --image=busybox \
  --namespace=boutique \
  --restart=Always \
  -- /bin/sh -c "exit 1"

  Step 2. Pod का status देखो

  kubectl get pod demo-crashloop -n boutique -w

  kubectl get pod demo-crashloop -n boutique

  kubectl delete pod demo-crashloop -n boutique