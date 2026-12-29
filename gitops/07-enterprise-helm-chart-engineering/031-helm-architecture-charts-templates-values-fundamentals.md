# Chapter 031 — Helm Architecture, Charts, Templates and Values Fundamentals

**Part 07 — Enterprise Helm Chart Engineering** | **Chapter 031 / 100**  
**Audience:** Platform engineers, SREs, Kubernetes administrators and GitOps practitioners  
**Toolchain:** Helm 4 with Helm 3 compatibility, Kubernetes, GitLab CI and Argo CD  
**Architecture:** Dev, Test, Staging and Production are separate namespaces in the **same Kubernetes cluster**. Each environment uses the same Helm chart, environment-specific values and a separate Argo CD Application.

> **Safety:** Use only generic sample names and disposable resources. Do not store credentials in values files. This chapter builds and tests a chart locally first; cluster installation is optional and requires authorization. Pin real application image digests before deployment.

## 1. Learning objectives

By the end, you will be able to:

1. Explain Helm charts, templates, values, releases and revision history.
2. Describe how Helm fits into GitLab CI and Argo CD GitOps.
3. Build a reusable chart for a non-root Kubernetes HTTP service.
4. Use helpers, labels, selectors, configuration and health probes consistently.
5. Apply environment-specific values without copying the chart.
6. Validate charts using `helm lint`, `helm template` and Kubernetes API dry runs.
7. Understand values merge precedence and type pitfalls.
8. Manage safe chart upgrades, rollback and GitOps ownership.
9. Identify chart-security risks and common operational failures.

## 2. Enterprise reference architecture

```mermaid
flowchart TD
    A["Trusted build and verified digest"] --> B["Reviewed GitOps change"]
    C["Reusable chart"] --> D["Argo CD renders Helm templates"]
    B --> D
    D --> E["Dev Application"]
    D --> F["Test Application"]
    D --> G["Staging Application"]
    D --> H["Production Application"]
```

Each Application selects one overlay and a matching destination namespace. These are deployment targets. Promote through them in order with separate approval gates.

The image digest is promoted unchanged between environments; only approved configuration and release policy differ. Argo CD renders Helm templates and manages desired-state reconciliation. **Do not simultaneously manage the same resources with independent `helm upgrade` and Argo CD workflows.**

## 3. Helm terminology

| Term | Meaning | SRE relevance |
| --- | --- | --- |
| Chart | Versioned package of Kubernetes templates and metadata | Reuse and review |
| Template | Go-template source that produces Kubernetes YAML | Rendering correctness |
| Values | Input data used during rendering | Environment configuration |
| Release | Helm-managed chart installation in a namespace | Upgrade and rollback history |
| Chart version | Version of chart package | Packaging compatibility |
| App version | Informational application version | Not an immutable artifact reference |
| Repository | HTTP chart repo or OCI registry | Distribution and access |
| Dependency | Referenced subchart/library chart | Supply-chain governance |
| `helm lint` | Static chart checks | Fast CI feedback |
| `helm template` | Render without installing | GitOps/CI validation |

Argo CD's Helm integration normally uses Helm as a **templating engine**; Argo CD, not Helm's release-state storage, tracks the deployed Application. Therefore, `helm rollback` is not the standard rollback method for an Argo CD-managed chart.

## 4. Helm chart anatomy

```text
charts/demo-app/
├── Chart.yaml
├── values.yaml
├── values.schema.json
├── .helmignore
└── templates/
    ├── _helpers.tpl
    ├── configmap.yaml
    ├── deployment.yaml
    ├── service.yaml
    └── serviceaccount.yaml
```

`Chart.yaml` describes the chart. `values.yaml` supplies defaults. Files in `templates/` render Kubernetes resources. Helper templates reduce duplication. A JSON schema validates expected value types and required fields.

Use an explicit dotted registry host for this lab. The schema checks the spelling of an optional registry port. The Deployment template also rejects ports above 65535. Verify connectivity, repository ownership and the actual digest separately. Keep release names lowercase and letter-led. The generated Service name must fit 63 characters without truncation. An explicit fullnameOverride must be unique in the namespace.

## 5. Lab prerequisites

- Bash and a pinned Helm CLI. This lab targets Helm 4 and retains Helm 3 compatibility. Helm 3 security support is scheduled to end February 10, 2027. Record the actual Helm version used by Argo CD separately. Only the optional live lab needs kubectl.
- An authorized Kubernetes context if performing optional installation.
- For installation only, a real verified `demo-app` image from Chapters 021–030 in an approved repository. Local rendering uses a synthetic digest.
- A sample application serving `GET /healthz` on port 8080 and optionally `GET /config`.
- A terminal supporting directory creation and text editing.

Verify:

```bash
helm version --short
mkdir -p charts/demo-app/templates environments/{dev,test,staging,prod}
```

**Windows PowerShell:** `New-Item -ItemType Directory -Force charts/demo-app/templates` creates the chart folder. The YAML below is cross-platform.

## 6. Create the chart metadata

`charts/demo-app/Chart.yaml`:

```yaml
apiVersion: v2
name: demo-app
description: Reusable, restricted Kubernetes application chart for GitOps labs
type: application
version: 0.1.0
appVersion: "1.0.0"
```

Chart API `v2` works with Helm 3 and 4. `version` identifies the chart package and `appVersion` is informational. Neither pins the workload image.

`charts/demo-app/.helmignore`:

```text
.git/
*.tmp
*.bak
.DS_Store
```

## 7. Define chart defaults

`charts/demo-app/values.yaml`:

```yaml
replicaCount: 2

image:
  repository: registry.example.com/training/demo-app
  digest: sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
  pullPolicy: IfNotPresent

nameOverride: ""
fullnameOverride: ""

serviceAccount:
  create: true
  name: ""

service:
  type: ClusterIP
  port: 80
  targetPort: 8080

config:
  appEnv: dev
  featureEnabled: false
  logLevel: info

resources:
  requests:
    cpu: 100m
    memory: 64Mi
  limits:
    cpu: 500m
    memory: 256Mi

deployment:
  maxSurge: 1
  maxUnavailable: 0
  minReadySeconds: 5
  progressDeadlineSeconds: 180

probes:
  startup:
    failureThreshold: 12
    periodSeconds: 5
  readiness:
    periodSeconds: 5
    timeoutSeconds: 2
  liveness:
    periodSeconds: 10
    timeoutSeconds: 2

securityContext:
  runAsUser: 65532
  runAsGroup: 65532
```

Create `values.schema.json` from section 16 before running any lint or render commands. The digest above is **synthetic** for offline chart rendering only. Replace it with an actual approved digest before any cluster installation. Never infer a real registry digest from a Docker tag.

## 8. Helpers for names and labels

`charts/demo-app/templates/_helpers.tpl`:

```gotemplate
{{- define "demo-app.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimAll "-" -}}
{{- end -}}

{{- define "demo-app.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimAll "-" -}}
{{- else -}}
{{- $name := printf "%s-%s" .Release.Name (include "demo-app.name" .) -}}
{{- if not (regexMatch "^[a-z]([-a-z0-9]*[a-z0-9])?$" $name) -}}
{{- fail "use a letter-led release name with lowercase letters, digits and hyphens" -}}
{{- end -}}
{{- if gt (len $name) 63 -}}
{{- fail "combined name exceeds 63 characters, choose a shorter name" -}}
{{- end -}}
{{- $name -}}
{{- end -}}
{{- end -}}

{{- define "demo-app.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
app.kubernetes.io/name: {{ include "demo-app.name" . | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "demo-app.selectorLabels" -}}
app.kubernetes.io/name: {{ include "demo-app.name" . | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}

{{- define "demo-app.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "demo-app.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}
```

Keep the release name and `nameOverride` stable. A Deployment selector is immutable. The sample release `demo-dev` yields `demo-dev-demo-app`. Start release names with a letter for portable Service names. Check for collisions after truncation. Where Argo CD uses `app.kubernetes.io/instance` for tracking, keep Application and Helm release names aligned or review the tracking configuration to prevent selector mismatches.

## 9. ServiceAccount template

`charts/demo-app/templates/serviceaccount.yaml`:

```gotemplate
{{- if .Values.serviceAccount.create }}
apiVersion: v1
kind: ServiceAccount
metadata:
  namespace: {{ .Release.Namespace | quote }}
  name: {{ include "demo-app.serviceAccountName" . | quote }}
  labels:
    {{- include "demo-app.labels" . | nindent 4 }}
automountServiceAccountToken: false
{{- end }}
```

With `serviceAccount.create: false` and an empty name, this helper selects `default`. Prefer an explicit reviewed identity. Ensure the referenced ServiceAccount exists and has the intended least-privilege permissions. Workload identity integrations may require explicitly configured projected tokens.

## 10. ConfigMap template

`charts/demo-app/templates/configmap.yaml`:

```gotemplate
apiVersion: v1
kind: ConfigMap
metadata:
  namespace: {{ .Release.Namespace | quote }}
  name: {{ include "demo-app.fullname" . }}-config
  labels:
    {{- include "demo-app.labels" . | nindent 4 }}
data:
  APP_ENV: {{ .Values.config.appEnv | quote }}
  FEATURE_ENABLED: {{ .Values.config.featureEnabled | toString | quote }}
  LOG_LEVEL: {{ .Values.config.logLevel | quote }}
```

ConfigMaps are for **nonsecret** values. Never template real credentials into them.

## 11. Deployment template

`charts/demo-app/templates/deployment.yaml`:

```gotemplate
{{- $registry := first (splitList "/" .Values.image.repository) -}}
{{- if and (contains ":" $registry) (gt (atoi (last (splitList ":" $registry))) 65535) -}}
{{- fail "registry port exceeds 65535" -}}
{{- end -}}
{{- if le (int .Values.deployment.progressDeadlineSeconds) (int .Values.deployment.minReadySeconds) -}}
{{- fail "progressDeadlineSeconds must exceed minReadySeconds" -}}
{{- end -}}
apiVersion: apps/v1
kind: Deployment
metadata:
  namespace: {{ .Release.Namespace | quote }}
  name: {{ include "demo-app.fullname" . | quote }}
  labels:
    {{- include "demo-app.labels" . | nindent 4 }}
spec:
  replicas: {{ .Values.replicaCount }}
  revisionHistoryLimit: 5
  minReadySeconds: {{ .Values.deployment.minReadySeconds }}
  progressDeadlineSeconds: {{ .Values.deployment.progressDeadlineSeconds }}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: {{ .Values.deployment.maxSurge }}
      maxUnavailable: {{ .Values.deployment.maxUnavailable }}
  selector:
    matchLabels:
      {{- include "demo-app.selectorLabels" . | nindent 6 }}
  template:
    metadata:
      labels:
        {{- include "demo-app.selectorLabels" . | nindent 8 }}
      annotations:
        checksum/config: {{ include (print $.Template.BasePath "/configmap.yaml") . | sha256sum | quote }}
    spec:
      serviceAccountName: {{ include "demo-app.serviceAccountName" . | quote }}
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: {{ .Values.securityContext.runAsUser }}
        runAsGroup: {{ .Values.securityContext.runAsGroup }}
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: demo-app
          image: {{ printf "%s@%s" .Values.image.repository .Values.image.digest | quote }}
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          ports:
            - name: http
              containerPort: {{ .Values.service.targetPort }}
          envFrom:
            - configMapRef:
                name: {{ include "demo-app.fullname" . }}-config
          startupProbe:
            httpGet:
              path: /healthz
              port: http
            failureThreshold: {{ .Values.probes.startup.failureThreshold }}
            periodSeconds: {{ .Values.probes.startup.periodSeconds }}
          readinessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: {{ .Values.probes.readiness.periodSeconds }}
            timeoutSeconds: {{ .Values.probes.readiness.timeoutSeconds }}
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: {{ .Values.probes.liveness.periodSeconds }}
            timeoutSeconds: {{ .Values.probes.liveness.timeoutSeconds }}
          resources:
            {{- toYaml .Values.resources | nindent 12 }}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop:
                - ALL
```

The checksum covers the entire rendered ConfigMap, including labels. Even a chart-version label change can restart Pods. A change to the live ConfigMap alone does not recalculate the checksum. A newly applied Pod template with a different checksum creates a Deployment revision. This is important because environment variables do not refresh in existing Pods when a ConfigMap changes.

**HPA caveat:** Later chapters will update this template to avoid independent `spec.replicas` management when HPA is enabled.

## 12. Service template

`charts/demo-app/templates/service.yaml`:

```gotemplate
apiVersion: v1
kind: Service
metadata:
  namespace: {{ .Release.Namespace | quote }}
  name: {{ include "demo-app.fullname" . | quote }}
  labels:
    {{- include "demo-app.labels" . | nindent 4 }}
spec:
  type: {{ .Values.service.type }}
  selector:
    {{- include "demo-app.selectorLabels" . | nindent 4 }}
  ports:
    - name: http
      port: {{ .Values.service.port }}
      targetPort: http
      protocol: TCP
```

The Service selects the same labels as the Deployment Pod template. A mismatch yields no ready backends.

## 13. Environment-specific values

Create:

```text
environments/
├── dev/values.yaml
├── test/values.yaml
├── staging/values.yaml
└── prod/values.yaml
```

`environments/dev/values.yaml`:

```yaml
replicaCount: 2
config:
  appEnv: dev
  featureEnabled: true
  logLevel: debug
```

`environments/test/values.yaml`:

```yaml
replicaCount: 2
config:
  appEnv: test
  featureEnabled: false
  logLevel: info
```

`environments/staging/values.yaml`:

```yaml
replicaCount: 3
config:
  appEnv: staging
  featureEnabled: false
  logLevel: info
```

`environments/prod/values.yaml`:

```yaml
replicaCount: 3
config:
  appEnv: prod
  featureEnabled: false
  logLevel: warn
```

These overlays do not override the synthetic default digest. **Before deploying**, replace `image.repository` with the approved path and set `image.digest` to the same actual verified digest in the approved values for each promoted environment. Never store secret values in overlays.

## 14. Validate the chart locally

From the repository root:

```bash
(
  set -eu
  helm lint charts/demo-app --strict
  for env in dev test staging prod; do
    file="environments/$env/values.yaml"
    helm lint charts/demo-app --strict --namespace "demo-$env" -f "$file"
    helm template "demo-$env" charts/demo-app --namespace "demo-$env" \
      -f "$file" > "rendered-$env.yaml"
    test -s "rendered-$env.yaml"
  done
)
```

Check the generated manifests for:

- Correct Deployment/Service selector alignment.
- Non-root security context and resource budgets.
- ConfigMap checksum annotation.
- Correct environment configuration.
- Digest-based image reference.
- Absence of plaintext secrets.

This chart explicitly emits `.Release.Namespace` in each resource. Confirm it matches the Argo CD destination. `helm template --namespace` alone does not inject the namespace into every arbitrary manifest. For offline checks use `helm template`. In this lab Helm 3.22.2 attempted Kubernetes discovery even with `helm install --dry-run=client`. Use only fresh outputs from a successful run. Exclude local render files from Git.

## 15. Values precedence and type behavior

Helm merges chart defaults and supplied values. A typical CLI precedence order is:

1. `values.yaml` chart defaults.
2. Values files supplied with `-f`, in order; later files take precedence.
3. Command-line overrides. Repeated flags of the same kind use the last assignment for a key. Avoid mixing `--set` and `--set-string` on the same key. `--set-string` forces a string and fails for schema booleans. Maps merge recursively and lists are replaced. Upgrade value reuse depends on flags, so supply the complete reviewed overlay with `--reset-values` for this exercise.

For example:

```bash
helm template demo-dev charts/demo-app --namespace demo-dev \
  -f environments/dev/values.yaml \
  --set replicaCount=1
```

Avoid unreviewed command-line overrides in GitOps because they make the release harder to audit. Prefer explicit values files committed to Git.

## 16. JSON schema validation

`charts/demo-app/values.schema.json`:

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "additionalProperties": false,
  "required": ["replicaCount","image","nameOverride","fullnameOverride","serviceAccount","service","config","resources","deployment","probes","securityContext"],
  "properties": {
    "replicaCount": {"type":"integer","minimum":1,"maximum":20},
    "image": {
      "type": "object",
      "additionalProperties": false,
      "required": ["repository","digest","pullPolicy"],
      "properties": {
        "repository": {"type":"string","pattern":"^[a-z0-9]+(-[a-z0-9]+)*(\\.[a-z0-9]+(-[a-z0-9]+)*)+(:[1-9][0-9]{0,4})?/[a-z0-9]+([._/-][a-z0-9]+)*$"},
        "digest": {"type":"string","pattern":"^sha256:[a-f0-9]{64}$","maxLength":71},
        "pullPolicy": {"enum":["IfNotPresent","Always"]}
      }
    },
    "nameOverride": {"type":"string","pattern":"^$|^[a-z]([-a-z0-9]*[a-z0-9])?$","maxLength":63},
    "fullnameOverride": {"type":"string","pattern":"^$|^[a-z]([-a-z0-9]*[a-z0-9])?$","maxLength":63},
    "serviceAccount": {
      "type": "object",
      "additionalProperties": false,
      "required": ["create","name"],
      "properties": {
        "create": {"type":"boolean"},
        "name": {"type":"string","pattern":"^$|^[a-z]([-a-z0-9]*[a-z0-9])?$","maxLength":63}
      }
    },
    "service": {
      "type": "object",
      "additionalProperties": false,
      "required": ["type","port","targetPort"],
      "properties": {
        "type": {"enum":["ClusterIP"]},
        "port": {"type":"integer","minimum":1,"maximum":65535},
        "targetPort": {"enum":[8080]}
      }
    },
    "config": {
      "type": "object",
      "additionalProperties": false,
      "required": ["appEnv","featureEnabled","logLevel"],
      "properties": {
        "appEnv": {"enum":["dev","test","staging","prod"]},
        "featureEnabled": {"type":"boolean"},
        "logLevel": {"enum":["debug","info","warn","error"]}
      }
    },
    "resources": {
      "type": "object",
      "additionalProperties": false,
      "required": ["requests","limits"],
      "properties": {
        "requests": {
          "type": "object",
          "additionalProperties": false,
          "required": ["cpu","memory"],
          "properties": {
            "cpu": {"type":"string","pattern":"^[1-9][0-9]*m$"},
            "memory": {"type":"string","pattern":"^[1-9][0-9]*Mi$"}
          }
        },
        "limits": {
          "type": "object",
          "additionalProperties": false,
          "required": ["cpu","memory"],
          "properties": {
            "cpu": {"type":"string","pattern":"^[1-9][0-9]*m$"},
            "memory": {"type":"string","pattern":"^[1-9][0-9]*Mi$"}
          }
        }
      }
    },
    "deployment": {
      "type": "object",
      "additionalProperties": false,
      "required": ["maxSurge","maxUnavailable","minReadySeconds","progressDeadlineSeconds"],
      "properties": {
        "maxSurge": {"type":"integer","minimum":0},
        "maxUnavailable": {"type":"integer","minimum":0},
        "minReadySeconds": {"type":"integer","minimum":0},
        "progressDeadlineSeconds": {"type":"integer","minimum":1}
      },
      "not": {"properties":{"maxSurge":{"const":0},"maxUnavailable":{"const":0}}}
    },
    "probes": {
      "type": "object",
      "additionalProperties": false,
      "required": ["startup","readiness","liveness"],
      "properties": {
        "startup": {
          "type": "object",
          "additionalProperties": false,
          "required": ["failureThreshold","periodSeconds"],
          "properties": {"failureThreshold":{"type":"integer","minimum":1},"periodSeconds":{"type":"integer","minimum":1}}
        },
        "readiness": {
          "type": "object",
          "additionalProperties": false,
          "required": ["periodSeconds","timeoutSeconds"],
          "properties": {"periodSeconds":{"type":"integer","minimum":1},"timeoutSeconds":{"type":"integer","minimum":1}}
        },
        "liveness": {
          "type": "object",
          "additionalProperties": false,
          "required": ["periodSeconds","timeoutSeconds"],
          "properties": {"periodSeconds":{"type":"integer","minimum":1},"timeoutSeconds":{"type":"integer","minimum":1}}
        }
      }
    },
    "securityContext": {
      "type": "object",
      "additionalProperties": false,
      "required": ["runAsUser","runAsGroup"],
      "properties": {"runAsUser":{"type":"integer","minimum":1},"runAsGroup":{"type":"integer","minimum":1}}
    }
  }
}
```

Helm validates the merged values, so overlays need only specify differences. The lab deliberately restricts CPU to positive millicores, memory to positive Mi, target port to the sample server’s 8080 and repository paths to a simple tag-free subset. These are chart choices. Extend the schema when adding chart features. Verify resource requests do not exceed limits separately. The Deployment guard checks the progress deadline at render time. Run both lint and template because lint alone can miss template failures.

This schema validates digest **syntax**, not existence, registry authenticity or signer trust. Production validation must verify the actual OCI artifact and supply-chain evidence.

## 17. Optional Helm installation lab

Use an authorized disposable Helm-only namespace with no Argo CD ownership. Put the real repository and digest in the Dev overlay. Review registry pull access and Kubernetes permissions, including Helm release storage. Validate the displayed endpoint and pin both clients to the same context. Use a fresh release name and stop if the release already exists.

```bash
unset confirmed
read -r -p "Approved lab context: " ctx &&
kubectl --context="${ctx:?missing context}" config view --minify \
  -o jsonpath='{.clusters[0].cluster.server}{"\n"}' &&
read -r -p "Retype verified context: " confirmed
labhelm() {
  [[ -n "${ctx:-}" && "$ctx" == "${confirmed:-}" ]] || return 1
  helm "$@" --kube-context "$ctx" --namespace demo-dev
}
(
  set -euo pipefail
  file=environments/dev/values.yaml
  read -r -p "Approved full repository@digest: " approved
  [[ "$approved" =~ ^[a-z0-9.-]+(:[0-9]+)?/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]]
  [[ "$approved" != registry.example.com/* && "$approved" != registry.example.com:* && "$approved" != *@sha256:$(printf 'a%.0s' {1..64}) ]]
  image=$(labhelm template demo-dev charts/demo-app -f "$file" \
    --show-only templates/deployment.yaml |
    kubectl --context="$ctx" -n demo-dev create --dry-run=client -f - \
      -o jsonpath='{.spec.template.spec.containers[0].image}')
  [[ "$image" == "$approved" ]]
  labhelm template demo-dev charts/demo-app -f "$file" |
    kubectl --context="$ctx" -n demo-dev create --dry-run=server --validate=strict -f -
  labhelm install demo-dev charts/demo-app -f "$file" --wait --timeout 5m
  labhelm status demo-dev
  labhelm history demo-dev
)
```

Proceed only after successful installation. Record the release history and inspect ready backends and HTTP responses using the Chapter 028 checks with Service `demo-dev-demo-app`. A server dry run tests the submitted objects, not Pod scheduling or image pulls. For an optional configuration upgrade, change only the Dev feature flag and recheck the rendered digest and checksum. Keep the approved image fixed.

```bash
(
  set -euo pipefail
  file=environments/dev/values.yaml
  read -r -p "Re-enter the approved installed repository@digest: " expected
  image_of() {
    kubectl --context="$ctx" -n demo-dev create --dry-run=client -f - \
      -o jsonpath='{.spec.template.spec.containers[0].image}'
  }
  current=$(kubectl --context="$ctx" -n demo-dev get deployment demo-dev-demo-app \
    -o jsonpath='{.spec.template.spec.containers[0].image}')
  candidate=$(labhelm template demo-dev charts/demo-app --is-upgrade -f "$file" \
    --show-only templates/deployment.yaml | image_of)
  [[ -n "$expected" && "$expected" == "$current" && "$candidate" == "$current" ]]
  labhelm upgrade demo-dev charts/demo-app --reset-values -f "$file" --wait --timeout 5m
  labhelm history demo-dev
)
```

Use section 21 for a reviewed rollback. Keep secret values out of Helm release storage.

## 18. GitLab CI validation

Example `.gitlab-ci.yml` job:

```yaml
stages: [validate]
helm_lint_and_render:
  stage: validate
  image:
    name: "registry.example.com/platform/helm@sha256:<APPROVED_TOOL_HEX>"
    entrypoint: [""]
  tags: [mr-validation]
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never
  script:
    - |
      set -eu
      helm lint charts/demo-app --strict
      for env in dev test staging prod; do
        file="environments/$env/values.yaml"
        helm lint charts/demo-app --strict --namespace "demo-$env" -f "$file"
        helm template "demo-$env" charts/demo-app --namespace "demo-$env" \
          -f "$file" > "rendered-$env.yaml"
        test -s "rendered-$env.yaml"
      done
```

Replace the tool image placeholder with an approved digest. Use a shell-capable runner without production credentials. The example keeps manifests out of CI artifacts. Add dedicated security and rendered-object checks. Neither Helm lint nor rendering verifies absence of sensitive data, registry availability or cluster admission.

## 19. Failure-injection exercises

Perform these locally first:

| Test | Fault | Expected result | Recovery |
| --- | --- | --- | --- |
| A | Invalid image digest format | Schema validation failure | Restore valid digest syntax |
| B | Invalid replica count | Schema validation failure | Restore supported count |
| C | Unsupported Service type | Schema validation failure | Use ClusterIP |
| D | Wrong selector labels | Service endpoints missing in live lab | Restore helper consistency |
| E | Missing ConfigMap | Pod config error in live lab | Restore ConfigMap |
| F | ConfigMap changed | Deployment checksum changes | Validate rendered Pod template |
| G | Bad template indentation | Helm render/lint error | Fix template structure |
| H | Synthetic secret marker in an allowed free-text input | Dedicated policy should reject it. Helm alone may accept it | Remove marker and verify the policy |
| I | Two managers own resources | Drift/overwrite risk | Select Helm or Argo CD ownership |
| J | Unavailable image digest | Image pull failure in live lab | Restore approved digest |

Do not deliberately commit real secrets or inject failures into shared workloads.

## 20. Troubleshooting runbook

| Symptom | Likely cause | Check |
| --- | --- | --- |
| `helm lint` fails | Chart metadata, schema or templates | Lint output |
| `helm template` fails | Missing values or Go-template error | Render with `--debug` |
| Wrong environment setting | Values precedence/overlay | Rendered ConfigMap |
| No Service endpoints | Selector mismatch or unready Pods | EndpointSlices and Pod labels |
| ConfigMap changed but app stale | No Pod-template revision | Check checksum annotation |
| ImagePullBackOff | Invalid/unavailable digest or registry auth | Pod events and registry |
| Helm upgrade times out | Probes, scheduling or quota | Deployment conditions/events |
| Argo CD OutOfSync | Git desired/live drift | Application diff |
| Release history confusing | Mixed Helm and Argo CD ownership | Identify authoritative controller |
| Schema passes but image fails | Syntax validation is not registry verification | Verify digest/signature |

## 21. SRE rollback and recovery

For a **Helm-managed disposable release**:

1. Inspect `labhelm history demo-dev`.
2. Confirm the previous chart revision and digest are retained.
3. Use `labhelm rollback demo-dev REVISION --wait --timeout 5m` with the reviewed positive revision number from history. Verify the resulting new revision.
4. Verify Pods, Service endpoints and user-facing SLIs.

For an **Argo CD-managed environment**:

1. Identify the last known-good Git commit and image digest.
2. Open a reviewed revert or approved emergency GitOps change.
3. Allow Argo CD to reconcile the chart output.
4. Verify Application sync/health, Deployment availability and SLIs.
5. Record incident timeline and follow-up actions.

Avoid manual changes that Argo CD will overwrite.

## 22. Operational metrics

Track chart rendering failures, Helm/Argo CD reconciliation errors, rollout duration, available replicas, image pull failures, config-driven restarts, Service endpoint readiness, error rate and p95/p99 latency. Set alerts from measured service objectives and real baselines.

## 23. Cleanup

For an independently Helm-managed disposable release:

```bash
labhelm history demo-dev &&
  read -r -p "Type demo-dev to remove your disposable release: " release &&
  [[ "$release" == demo-dev ]] &&
  labhelm uninstall demo-dev --wait --timeout 5m
```

Only uninstall if you created and own that release. For Argo CD-managed resources, remove or update desired state through reviewed GitOps changes. Do not delete shared namespaces.

## 24. Acceptance checklist

- [ ] Chart metadata, defaults, helpers and templates created.
- [ ] Deployment, Service, ConfigMap and ServiceAccount render correctly.
- [ ] Image reference uses digest syntax.
- [ ] Values schema rejects malformed inputs.
- [ ] Dev/Test/Staging/Prod overlays render from one chart.
- [ ] ConfigMap changes alter the Pod-template checksum.
- [ ] Non-root runtime, probes and resources are present.
- [ ] No plaintext secrets are stored in chart values.
- [ ] GitLab CI lint/render validation designed.
- [ ] Helm vs Argo CD ownership and rollback explained.
- [ ] Optional installation used only a real verified digest.
- [ ] Failure-injection results and recovery documented.

## 25. Evidence worksheet

```text
CHAPTER 031 — HELM CHART FUNDAMENTALS
Date:
Repository / source commit:
Helm version:
Chart name / version:
Approved image digest:
helm lint result:
Dev render result:
Test render result:
Staging render result:
Production render result:
Values schema negative tests:
ConfigMap checksum before/after:
Deployment selector / Service selector:
Security context and resources:
Optional Helm release / namespace:
GitOps ownership decision:
Rollback plan:
Reviewer:
Open risks and owners:
```

## 26. Knowledge checks

1. What is the difference between a chart and a Helm release?
2. Why does Argo CD typically not use Helm release history?
3. Why must image digest pinning be enforced separately from chart versioning?
4. How does Helm values precedence work?
5. Why can a ConfigMap change require a Deployment revision?
6. Why should selector labels remain stable?
7. What does a values schema validate, and what does it not validate?
8. Why should a single chart serve four environment namespaces?

## 27. Completion

**Pass:** You can render and validate one reusable, secure Helm chart for four namespaces, demonstrate schema and configuration-rollout behavior, and document GitLab CI and Argo CD ownership boundaries.

## Official references

- [Helm charts](https://helm.sh/docs/topics/charts/)
- [Named templates](https://helm.sh/docs/chart_template_guide/named_templates/)
- [Values files](https://helm.sh/docs/chart_template_guide/values_files/)
- [Chart development tips](https://helm.sh/docs/howto/charts_tips_and_tricks/)
- [Lint](https://helm.sh/docs/helm/helm_lint/)
- [Template](https://helm.sh/docs/helm/helm_template/)
- [Install](https://helm.sh/docs/helm/helm_install/)
- [Upgrade](https://helm.sh/docs/helm/helm_upgrade/)
- [Rollback](https://helm.sh/docs/helm/helm_rollback/)
- [Uninstall](https://helm.sh/docs/helm/helm_uninstall/)
- [Argo CD Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Helm 3 support timeline](https://docs.helm.sh/blog/helm-v3-end-of-life/)
- [Helm 3 chart compatibility](https://helm.sh/docs/v3/topics/charts/)

---

[← Previous · 030](../06-kubernetes-deployment-fundamentals/030-kubernetes-deployment-connectivity-release-reliability-capstone.md) · [GitOps index](../README.md) · [Next · 032 →](032-advanced-helm-templates-functions-helpers-values-schema-design.md)
