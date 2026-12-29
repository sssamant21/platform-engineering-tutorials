"""Explicitly opted-in read-only GCP Compute/GKE inventory. No cloud writes."""
from __future__ import annotations
import argparse,json
from contextlib import ExitStack
from gcp_lab import Scope,LabError,inventory

def collect(project,zone,*,max_items=100):
    scope=Scope(project,zone);scope.validate()
    if type(max_items) is not int or not 1<=max_items<=10000:raise LabError("invalid item budget")
    if not zone.endswith(tuple("-"+c for c in "abcdefghijklmnopqrstuvwxyz")):
        raise LabError("a zone such as us-central1-a is required")
    try:
        import google.auth
        from google.cloud import compute_v1,container_v1
    except ImportError as exc:
        raise LabError("install reviewed google-auth, google-cloud-compute and google-cloud-container") from exc
    credentials,adc_project=google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    if adc_project and adc_project!=project:
        raise LabError("ADC default project differs from requested project")
    with ExitStack() as stack:
        compute=stack.enter_context(compute_v1.InstancesClient(credentials=credentials))
        gke=stack.enter_context(container_v1.ClusterManagerClient(credentials=credentials))
        vms=[];clusters=[]
        for obj in compute.list(project=project,zone=zone,timeout=10):
            if len(vms)+len(clusters)>=max_items:raise LabError("resource budget exceeded")
            vms.append({"name":obj.name,"status":obj.status or "unknown"})
        parent=f"projects/{project}/locations/{zone}"
        response=gke.list_clusters(parent=parent,timeout=10)
        if response.missing_zones:raise LabError("incomplete cluster inventory")
        for obj in response.clusters or []:
            if len(vms)+len(clusters)>=max_items:raise LabError("resource budget exceeded")
            clusters.append({"name":obj.name,"status":container_v1.Cluster.Status(obj.status).name})
    result=inventory(scope,compute=vms,gke=clusters,max_items=max_items)
    result.update({"mode":"live-read-only","mutations":0})
    return result

def main(argv=None):
    p=argparse.ArgumentParser(allow_abbrev=False,description="Opt-in read-only GCP Compute/GKE inventory")
    p.add_argument("--allow-live",action="store_true")
    p.add_argument("--project",required=True)
    p.add_argument("--zone",required=True)
    p.add_argument("--max-items",type=int,default=100)
    args=p.parse_args(argv)
    if not args.allow_live:p.error("--allow-live is required")
    try:
        report=collect(args.project,args.zone,max_items=args.max_items)
    except Exception:
        p.error("inventory failed. Check scope, authorization, limits and provider health")
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
