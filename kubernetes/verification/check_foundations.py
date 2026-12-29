"""Additional 001–010 checks. No server credentials or cluster needed."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import json
import os
import re
import yaml
from markdown_it import MarkdownIt

files = sorted((Path(__file__).resolve().parents[1] / "chapters").glob("*.md"))[:10]
parser = MarkdownIt()
counts = Counter()
paths = {}
help_text = {}
objects = {}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def call(*args):
    return run(args, capture_output=True, check=True, text=True, timeout=45, env=env).stdout


with TemporaryDirectory() as scratch:
    env = dict(os.environ, HOME=scratch, KUBECONFIG=scratch + "/lab",
               MINIKUBE_HOME=scratch, MINIKUBE_WANTUPDATE_NOTIFICATION="false")
    for file in files:
        n = file.name[:3]
        tokens = parser.parse(file.read_text(encoding="utf8"))
        for token in tokens:
            if token.type != "fence":
                continue
            body = token.content
            counts[token.info] += 1
            if n == "006" and token.info == "yaml":
                cfg = Path(env["KUBECONFIG"])
                cfg.write_text(body, encoding="utf8")
                require(call("kubectl","config","current-context").strip() == "demo-context", n)
                overlay = scratch + "/overlay"
                call("kubectl","--kubeconfig",overlay,"config","set-context","other",
                     "--cluster=demo-cluster","--user=demo-user","--namespace=kube-system")
                env["KUBECONFIG"] += os.pathsep + overlay
                require(call("kubectl","--context","other","config","view","--minify",
                             "-o","jsonpath={.contexts[0].context.namespace}") == "kube-system", n)
                require("other" not in call("kubectl","--kubeconfig",str(cfg),"config","get-contexts"), n)
                counts["local config assertions"] += 3
            if token.info not in ("powershell","bash"):
                continue
            for content in re.findall(r"@'\n(apiVersion:.*?|kind: Cluster.*?)\n'@", body, re.S):
                for obj in yaml.safe_load_all(content):
                    kind = obj["kind"]
                    if kind == "Cluster":
                        roles = [node["role"] for node in obj["nodes"]]
                        require(roles == ["control-plane"] + ["worker"]*(2 if n=="010" else 1), n)
                        counts["kind layouts"] += 1
                    else:
                        meta = obj["metadata"]
                        objects[n,kind,meta.get("namespace"),meta["name"]] = obj
            for line in body.replace("\\\n"," ").splitlines():
                cmd = re.search(r'(?<![\w-])(kind|kubeadm|minikube|Invoke-Ch007Profile|k8lab|Invoke-Ch007Mini)\s+(?:-n\s+\S+\s+)?([a-z][a-z-]*)(?:\s+([a-z-]+))?(?:\s+([a-z-]+))?',line)
                if not cmd or line.lstrip().startswith(("#","function ")) or "throw " in line:
                    continue
                program,verb,sub,third = cmd.groups()
                if program == "Invoke-Ch007Profile":
                    program = "minikube"
                if program in ("k8lab","Invoke-Ch007Mini"):
                    program = "kubectl"
                if program == "kind" and verb not in ("get","version","load","create","delete"):
                    continue
                if program == "kubeadm" and verb not in ("init","join","token","version","config"):
                    continue
                path = [program,verb]
                if sub and verb in ("create","delete","load","token","profile","addons","config","rollout"):
                    if program != "kubectl" or verb != "delete":
                        path.append(sub)
                if program == "kind" and verb == "get":
                    path.append(sub)
                if program == "kubeadm" and verb == "config":
                    path.append(third)
                flags = re.findall(r'(?<!\S)--[a-z][a-z-]*',line.replace("'--'", "--").split(" -- ")[0])
                paths.setdefault(tuple(path),set()).update(flags)
                counts[program+" lines"] += 1
    for path, flags in paths.items():
        help_text[path] = call(*path,"--help")
        for flag in flags:
            require(re.search(re.escape(flag)+r'\b',help_text[path]), (path,flag))
    print("Additional help paths",len(paths))
    for (n,kind,ns,name),obj in objects.items():
        if kind != "Service":
            continue
        spec = obj["spec"]
        matched = [d["spec"]["template"] for (ch,k,space,_),d in objects.items()
                   if (ch,k,space)==(n,"Deployment",ns) and
                   spec["selector"].items() <= d["spec"]["template"]["metadata"]["labels"].items()]
        require(len(matched)==1,(n,name))
        container = matched[0]["spec"]["containers"][0]
        port = spec["ports"][0]
        require(port["port"]==80 and any(p["containerPort"]==80 and
                port["targetPort"] in (p["name"],80) for p in container["ports"]), n)
        require(container["readinessProbe"]["httpGet"]["port"] in ("http",80),n)
        counts["Service chains"] += 1
    require(counts["Service chains"]==3 and counts["kind layouts"]==4,counts)
    require(counts["local config assertions"]==3,counts)
    print(counts)
