#!/usr/bin/env python3
import yaml
import aws_cdk as cdk
from salesforce_zero_etl.salesforce_zero_etl_stack import SalesforceZeroEtlStack

app = cdk.App()

# Load configuration
with open("configs/account_config.yaml", 'r') as file:
    config = yaml.safe_load(file)

# Get stage from context, default: beta
stage = app.node.try_get_context("stage") or "beta"

# Get params from config file for individual account
account_config = config['accounts'][stage]
account_id = account_config['account']
if account_config.get('region') is None:
    region_id = config['common']['region']
else:
    region_id = account_config['region']
salesforce_instance_name = account_config['salesforce_instance_name']

# If you don't specify 'env', this stack will be environment-agnostic.
# Account/Region-dependent features and context lookups will not work,
# but a single synthesized template can be deployed anywhere.
# For more information, see https://docs.aws.amazon.com/cdk/latest/guide/environments.html

# Create Stack

SalesforceZeroEtlStack(app, f"Salesforce-ZeroETL-{salesforce_instance_name}",
                       env=cdk.Environment(account=account_id, region=region_id),
                       stage=stage, salesforce_instance_name=salesforce_instance_name
                       )

app.synth()
