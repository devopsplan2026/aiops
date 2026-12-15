Step:1
 Need to check "eks-cluster-node-role"
 IAM >> Roles >> eks-cluster-node-role
 Permission policies:
 - AmazonEC2ContainerRegistryReadOnly
 - AmazonEKS_CNI_Policy
 - AmazonEKSWorkerNodePolicy
 - CloudWatchAgentServerPolicy
   Inside "CloudWatchAgentServerPolicy" you can check the polcies: CloudWatch, CloudWatch Logs, EC2, Systems Manager, X-Ray

TO make sure that this particular role has permission to create new logs groups, create new logs streams, and describe those log streams. So we will just create inline policy in json.

{
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Action": [
            "logs:CreateLogGroup",
            "logs:CreateLogStream",
            "logs:PutLogEvents",
            "logs:DescribeLogStreams"
        ],
        "Resource": "*"
    }]
}

Name "FluentBitCloudWatchPolicy"

---

Now we are importing "FluentBitCloudWatchPolicy" locally

Run:

helm repo add aws https://aws.github.io/eks-charts

helm repo update

helm upgrade --install aws-for-fluent-bit aws/aws-for-fluent-bit \
  --namespace amazon-cloudwatch \
  --create-namespace \
  --set cloudWatchLogs.enabled=true \
  --set cloudWatchLogs.region=us-east-1 \
  --set cloudWatchLogs.logGroupName=/eks/boutique/pods \
  --set cloudWatchLogs.logStreamPrefix=from-fluent-bit- \
  --set cloudWatchLogs.autoCreateGroup=true \
  --set cloudWatch.enabled=false \
  --set firehose.enabled=false \
  --set kinesis.enabled=false \
  --set elasticsearch.enabled=false


Now go to aws and check "cloudwatch >> log management"

aws iam list-attached-role-policies --role-name eks-cluster-node-role


--------------

Not exactly — that Helm command alone only creates one of those 4 log groups. Here's what actually created each:

┌────────────────────────────────────┬─────────────────────────────────────────────────────────────────────────────────┐
│             Log Group              │                               How it was created                                │
├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────┤
│ /eks/boutique/pods                 │ The Helm command (Fluent Bit sends pod logs here)                               │
├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────┤
│ /aws/eks/fluentbit-cloudwatch/logs │ Created earlier when Fluent Bit was using the default config (Revision 1 & 2)   │
├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────┤
│ /aws/eks/eks-cluster/cluster       │ aws eks update-cluster-config — we enabled EKS control plane logging separately │
├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────┤
│ /app/production                    │ aws logs create-log-group — we created it manually                              │
└────────────────────────────────────┴─────────────────────────────────────────────────────────────────────────────────┘

So to get all 4 log groups from scratch, you need 3 commands:

# 1. Fluent Bit — creates /eks/boutique/pods
helm upgrade --install aws-for-fluent-bit aws/aws-for-fluent-bit \
  --namespace amazon-cloudwatch \
  --create-namespace \
  --set cloudWatchLogs.enabled=true \
  --set cloudWatchLogs.region=us-east-1 \
  --set cloudWatchLogs.logGroupName=/eks/boutique/pods \
  --set cloudWatchLogs.logStreamPrefix=from-fluent-bit- \
  --set cloudWatchLogs.autoCreateGroup=true \
  --set cloudWatch.enabled=false \
  --set firehose.enabled=false \
  --set kinesis.enabled=false \
  --set elasticsearch.enabled=false

# 2. EKS control plane logging — creates /aws/eks/eks-cluster/cluster
aws eks update-cluster-config --name eks-cluster --region us-east-1 \
  --logging '{"clusterLogging":[{"types":["api","audit","authenticator","controllerManager","scheduler"],"enabled":true}]}'

# 3. App production log group — created manually
aws logs create-log-group --log-group-name /app/production --region us-east-1

And don't forget the IMDS hop limit fix on worker nodes (needed before Fluent Bit can work):

aws ec2 modify-instance-metadata-options --instance-id <INSTANCE_ID> \
  --http-put-response-hop-limit 2 --http-tokens required


 Getting current EKS worker node instance IDs

aws ec2 describe-instances \

   --filters "Name=tag:eks:cluster-name,Values=eks-cluster" "Name=instance-state-name,Values=running" \
    --query "Reservations[].Instances[].[InstanceId,PrivateDnsName]" --output table



Phase 2

go to IAM role and create a role "aiops-lambda-role" with default permission's.
Now go inside "aiops-lambda-role" and create inline policy.

Role name: aiops-lambda-role
Policy name: aiops-read-access

{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EKSReadAccess",
      "Effect": "Allow",
      "Action": [
        "eks:DescribeCluster",
        "eks:ListClusters",
        "eks:ListNodegroups",
        "eks:DescribeNodegroup"
      ],
      "Resource": "*"
    },
    {
      "Sid": "CloudWatchReadAccess",
      "Effect": "Allow",
      "Action": [
        "cloudwatch:GetMetricStatistics",
        "cloudwatch:ListMetrics",
        "logs:FilterLogEvents",
        "logs:DescribeLogGroups",
        "logs:DescribeLogStreams"
      ],
      "Resource": "*"
    }
  ]
}

What it's basically doing now is lambda will have permissions to read your cluster resources, that's EKS resources.
So by default, AWS works with zero trust policy. Every service has to authenticate with another service befor it makes any calls, and the roles and permissions helps you do that. so here these are the permissions we will give to this lambda role.


Now we create Lambda funtions.

- We can go inside project projects >> aiops-assistent >> lambda >> fetch metrics >> lambda_funtion.py 
  here you can see we are providing "prometheus URL"

- kubectl get svc -n monitoring 
  Here you can see "kube-prometheus-stack-prometheus" have a cluster ip. so means we are just accessible with the internal cluster, So means when will try to call logs and metrices then agent should not able to connect with that. So we need to change that with load-balance service. 

  Run:
kubectl patch svc kube-prometheus-stack-prometheus -n monitoring -p '{"spec":{"type":"LoadBalancer"}}'

kubectl get svc kube-prometheus-stack-prometheus -n monitoring 

Now take loadbalance external ip and paste inside matrises lambda function.


Now we are going on aws and creating lambda function

---- ---- ---- 

Name: aiops-fetch-logs

Runtime: Python

General >> Custom execution role: choose aiops-lambda-role 

Rest setings should be default.


Now go to vs-code and copy the code and paste.

After pasting click on "Deploy code".

For testing: 

{
  "parameters": [
    {
      "name": "filter_pattern",
      "value": "ERROR"
    },
    {
      "name": "log_group_name",
      "value": "/eks/boutique/pods"
    },
    {
      "name": "hours_back",
      "value": "1"
    },
    {
      "name": "region",
      "value": "us-east-1"
    }
  ]
}

----

Name: aiops-fetch-health

Runtime: Python

General >> Custom execution role: choose aiops-lambda-role 

Rest setings should be default.


Now go to vs-code and copy the code and paste.

After pasting click on "Deploy code".

For testing: 

{
  "parameters": [
    {
      "name": "filter_pattern",
      "value": "ERROR"
    },
    {
      "name": "log_group_name",
      "value": "/eks/boutique/pods"
    },
    {
      "name": "hours_back",
      "value": "1"
    },
    {
      "name": "region",
      "value": "us-east-1"
    }
  ]
}


Name: aiops-fetch-metrices

Runtime: Python

General >> Custom execution role: choose aiops-lambda-role 

Rest setings should be default.


Now go to vs-code and copy the code and paste.

After pasting click on "Deploy code".

For testing: 

{
  "parameters": [
    {
      "name": "filter_pattern",
      "value": "ERROR"
    },
    {
      "name": "log_group_name",
      "value": "/eks/boutique/pods"
    },
    {
      "name": "hours_back",
      "value": "1"
    },
    {
      "name": "region",
      "value": "us-east-1"
    }
  ]
}


Phase 3

We are creating custom policy for bedrock. go to aws iam role and create custom policy
Policy name: bedrock-permissions

{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "BedrockModelInvoke",
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ],
      "Resource": [
        "arn:aws:bedrock:*::foundation-model/*",
        "arn:aws:bedrock:*:*:inference-profile/*"
      ]
    },
    {
      "Sid": "LambdaInvoke",
      "Effect": "Allow",
      "Action": "lambda:InvokeFunction",
      "Resource": "arn:aws:lambda:*:*:function:aiops-*"
    }
  ]
}


Now you can go aws bedrock here we have option to create agent but some time showing error and need to take approval for model.  we can deploy the code via script.

Now go to vs-code and deploy.sh run.