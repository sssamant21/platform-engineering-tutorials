# Chapter 078 preview procedures

The local lab runs with `bash run-native.sh`. The following commands are separate reference patterns for authorized environments. Set the variables from a trusted deployment record and verify them independently. Protect raw output and avoid shell tracing.

## Pulumi

Use the intended project directory after verifying the backend and provider credentials. Preview runs the program. Review source and policy configuration before execution.

~~~bash
pulumi whoami --json
pulumi stack ls
pulumi preview --stack "${REVIEWED_STACK:?}" --diff --non-interactive
~~~

Compare the returned resource URNs, proposed operations and policy enforcement with the reviewed release. A later update requires its own checks.

## AWS CloudFormation

Inspect an existing change set by its reviewed ID. Creating one writes AWS metadata and is outside the local exercise.

~~~bash
aws sts get-caller-identity
aws cloudformation describe-change-set --region "${AWS_REGION:?}" \
  --stack-name "${STACK_ID:?}" --change-set-name "${CHANGE_SET_ID:?}" --output json
~~~

Verify account, region, stack, change set, status, execution status, capabilities, parameter values and all pages. Inspect nested stacks separately. Do not execute a stale, incomplete or unexpected change set.

## Azure Bicep

What-if uses Azure APIs and requires deployment permissions. This example assumes a reviewed resource-group deployment. Verify tenant and subscription before invoking what-if. Supply the exact approved parameters for the intended scope.

~~~bash
az account show --subscription "${SUBSCRIPTION_ID:?}"
az deployment group what-if --subscription "${SUBSCRIPTION_ID:?}" \
  --resource-group "${RESOURCE_GROUP:?}" --template-file "${TEMPLATE_FILE:?}" \
  --parameters "@${PARAMETERS_JSON:?}" --mode Incremental
~~~

Investigate unresolved expressions and ignored resources. Do not use this group-scoped pattern for subscription or management-group deployments. No deployment command is included.
