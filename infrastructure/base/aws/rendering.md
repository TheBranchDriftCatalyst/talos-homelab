# Temporary Cycles renderer

Flux installs the definition, composition and reaper only. Never add the temporary XR to a reconciled kustomization. Create one XGPURenderingInstance named cycles-render with spec.subnetId set to a default subnet in the us-east-2 GPU VPC. This starts one billable on-demand g6e.2xlarge with an encrypted 150 GiB root disk and public IPv4 for egress. No inbound rules. The AMI and VPC follow apps/gpu-image-l40s.yaml. Check AMI availability and instance offerings first.

Use scripts/render-cycles/Render-Cloud.command beside a self-contained Sublevel-4K.blend on the Mac with the catalyst cluster context, AWS CLI, Session Manager plugin, jq and FFmpeg. The caller needs AWS EC2 describe, IAM GetInstanceProfile and SSM session, command and status permissions. The instance only uses catalyst-ssm. The launcher pins the host key via SSM, copies the scene and worker via SSH over SSM and retrieves ten frames at a time. Use a fresh frames directory for each changed scene. The worker uses Blender 5.3.1 and OptiX. Verify Linux release availability before provisioning. The launcher checks for a public checksum.

The client deletes its own claim on exit. A reaper checks every five minutes for a six-hour-old claim. Guest shutdown is a secondary backstop. These are not guaranteed spending limits. If interrupted, verify deletion in Crossplane and EC2, including EBS. Manual cleanup after checking ownership:

    kubectl get xgpurenderinginstances.aws.catalyst.io cycles-render -o yaml
    kubectl delete xgpurenderinginstances.aws.catalyst.io cycles-render
    aws ec2 describe-instances --region us-east-2 --filters Name=tag:Name,Values=cycles-render --query 'Reservations[].Instances[].[InstanceId,State.Name]'
