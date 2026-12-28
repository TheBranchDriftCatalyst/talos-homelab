#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH" AWS_DEFAULT_REGION=us-east-2 AWS_REGION=us-east-2 AWS_PAGER="" AWS_DEFAULT_OUTPUT=json
for tool in kubectl aws session-manager-plugin ssh-keygen ssh scp jq ffmpeg curl; do command -v "$tool" >/dev/null; done
test -s Sublevel-4K.blend
mkdir -p frames
kind=xgpurenderinginstances.aws.catalyst.io
test "$(kubectl config current-context)" = admin@catalyst-cluster
kubectl wait --for=condition=Established crd/$kind --timeout=90s
kubectl get composition xgpurenderinginstance-aws
kubectl get cronjob cycles-render-reaper -n crossplane-system
kubectl auth can-i delete "$kind"
aws sts get-caller-identity
url=https://download.blender.org/release/Blender5.3
pkg=blender-5.3.1-linux-x64.tar.xz
sum=$(curl -fsSL "$url/blender-5.3.1.sha256" | awk -v p="$pkg" '$2==p || $2=="*"p {print $1}')
[[ "$sum" =~ ^[0-9a-f]{64}$ ]]
curl -fsIL "$url/$pkg" >/dev/null
aws ec2 describe-images --image-ids ami-059ac32deae89a373 | jq -e '.Images[0].State=="available" and .Images[0].Architecture=="x86_64"'
aws iam get-instance-profile --instance-profile-name catalyst-ssm >/dev/null
zones=$(aws ec2 describe-instance-type-offerings --location-type availability-zone --filters Name=instance-type,Values=g6e.2xlarge | jq '[.InstanceTypeOfferings[].Location]')
subnet=$(aws ec2 describe-subnets --filters Name=vpc-id,Values=vpc-0fa8197c81c9c151f Name=default-for-az,Values=true | jq -er --argjson z "$zones" '[.Subnets[]|select(.AvailableIpAddressCount>0 and (.AvailabilityZone as $a | $z|index($a)))][0].SubnetId')
tmp=$(mktemp -d)
ssh-keygen -q -t ed25519 -N '' -f "$tmp/key"
run=$(uuidgen | tr '[:upper:]' '[:lower:]')
cleanup(){
 if [ "$(kubectl get "$kind" cycles-render -o jsonpath='{.metadata.labels.run}' || true)" = "$run" ]; then
  kubectl delete "$kind" cycles-render --timeout=180s || echo "CHECK AWS CLEANUP for cycles-render" >&2
 else echo "Check claim and AWS state for run $run" >&2; fi
 rm -f "$tmp/key" "$tmp/key.pub" "$tmp/hosts" "$tmp/hosts.old"
}
trap cleanup EXIT
trap 'exit 1' INT TERM HUP
kubectl create -f - <<EOF
apiVersion: aws.catalyst.io/v1alpha1
kind: XGPURenderingInstance
metadata:
  name: cycles-render
  labels: {run: "$run"}
spec: {subnetId: "$subnet"}
EOF
kubectl wait --for=condition=Ready "$kind/cycles-render" --timeout=15m
id=$(kubectl get "$kind" cycles-render -o jsonpath='{.status.instanceId}')
[[ "$id" =~ ^i-[0-9a-f]+$ ]]
aws ec2 describe-instances --instance-ids "$id" | jq -e '.Reservations[0].Instances[0] | .InstanceType=="g6e.2xlarge" and any(.Tags[]; .Key=="Name" and .Value=="cycles-render")'
for _ in {1..60}; do
 if aws ssm describe-instance-information --filters Key=InstanceIds,Values="$id" | jq -e '.InstanceInformationList[0].PingStatus=="Online"' >/dev/null; then break; fi
 sleep 5
done
pub=$(cut -d' ' -f1-2 "$tmp/key.pub")
params=$(jq -n --arg cmd "set -eu; install -d -m 700 -o ec2-user -g ec2-user /home/ec2-user/.ssh; echo '$pub' >> /home/ec2-user/.ssh/authorized_keys; chown ec2-user:ec2-user /home/ec2-user/.ssh/authorized_keys; chmod 600 /home/ec2-user/.ssh/authorized_keys; cat /etc/ssh/ssh_host_ed25519_key.pub" '{commands:[$cmd]}')
cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --parameters "$params" --query Command.CommandId --output text)
aws ssm wait command-executed --instance-id "$id" --command-id "$cmd"
aws ssm get-command-invocation --instance-id "$id" --command-id "$cmd" --query StandardOutputContent --output text | awk -v id="$id" '/^ssh-ed25519 /{print id,$1,$2}' > "$tmp/hosts"
opts=(-i "$tmp/key" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$tmp/hosts" -o "ProxyCommand=aws ssm start-session --target %h --document-name AWS-StartSSHSession --parameters portNumber=%p")
host=ec2-user@$id
# shellcheck disable=SC2029
remote(){ ssh "${opts[@]}" "$host" "$@"; }
remote "set -e; nvidia-smi -L; sudo dnf install -y libX11 libXi libXrender libXfixes libXext libxkbcommon libSM mesa-libGL libglvnd-egl xz; curl -fSL '$url/$pkg' -o blender.tar.xz; echo '$sum  blender.tar.xz' | sha256sum -c -; mkdir blender; tar -xf blender.tar.xz -C blender --strip-components=1; blender/blender -v"
scp "${opts[@]}" Sublevel-4K.blend worker.py "$host:"
for ((first=1;first<=360;first+=10)); do
 last=$((first+9))
 complete=yes
 for ((i=first;i<=last;i++)); do test -s "frames/$(printf '%04d' "$i").png" || complete=no; done
 [ "$complete" = yes ] && continue
 remote "blender/blender -b Sublevel-4K.blend --python-exit-code 1 -P worker.py -- OPTIX $first $last"
 stage=$(mktemp -d frames/batch.XXXXXX)
 remote "cd frames && tar -cf - *.png" | tar -xf - -C "$stage"
 for ((i=first;i<=last;i++)); do test -s "$stage/$(printf '%04d' "$i").png"; done
 mv "$stage"/*.png frames/
 rmdir "$stage"
 remote 'rm -f frames/*.png'
done
cleanup
trap - EXIT
bash finish.sh
