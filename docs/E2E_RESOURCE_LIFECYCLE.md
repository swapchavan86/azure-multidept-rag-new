# Portfolio E2E resource lifecycle

The E2E cleanup script never creates resources. Create a dedicated test-only resource group and apply both marker tags before using it:

    az group create --name rg-rag-e2e-<suffix> --location centralindia --tags portfolio-project=azure-multidept-rag portfolio-test=true

Preview the target and command without running tests or deleting resources:

    .\infra\scripts\run-e2e-and-cleanup.ps1 -ResourceGroupName rg-rag-e2e-<suffix> -DryRun -DeleteResourceGroup

Run the selected tests and delete the verified test resource group in the script's finally block, even if the test command fails:

    .\infra\scripts\run-e2e-and-cleanup.ps1 -ResourceGroupName rg-rag-e2e-<suffix> -TestCommand { python -m pytest -m azure_e2e -q } -DeleteResourceGroup

Deletion is irreversible. The script requires the rg-rag-e2e- name prefix and both portfolio marker tags, then checks them again immediately before deletion. It will not delete an unmarked/shared resource group. Do not tag a resource group containing resources outside this portfolio test run.
