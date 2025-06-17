# Salesforce Zero-ETL Integration with AWS

This project provides AWS CDK infrastructure code to set up a Salesforce Zero-ETL integration with AWS Glue and Amazon Redshift. Zero-ETL enables seamless data transfer from Salesforce to AWS without building and maintaining traditional ETL pipelines.

## Project Overview

This CDK application creates the necessary AWS resources for establishing a Zero-ETL connection between Salesforce and AWS:

1. **KMS Key** - For encrypting secrets used in the Zero-ETL connection
2. **Secrets Manager Secret** - To store Salesforce connection credentials and Redshift master user password
3. **IAM Roles**:
   - Connection Role - For the Glue-Salesforce Zero-ETL Connection
   - Target Role - For the Glue Zero-ETL target resources
   - Redshift IAM Role - For Redshift cluster permissions
4. **S3 Bucket**:
   - S3 bucket for AWS Glue database as Target Resource
5. **Amazon Redshift**:
   - Single-node Redshift cluster as an additional target for Salesforce data
   - VPC Security Group for Redshift access control
   - Subnet Group for Redshift networking

## Architecture

![](./SFDC_Connect_ETL.png)

The infrastructure provisions the following components:
- Secrets Manager for storing Salesforce OAuth credentials and Redshift master user password
- IAM roles with appropriate permissions for:
  - Glue connections
  - Zero-ETL integration
  - S3 access for target data
  - CloudWatch logging
  - VPC networking
  - Redshift cluster access
- S3 bucket for AWS Glue database as Target Resource
- Amazon Redshift cluster for direct SQL access to Salesforce data

## Configuration

The project uses a YAML configuration file (`configs/account_config.yaml`) to manage deployment parameters:

```yaml
accounts:
  beta:
    account: "<account-id>"
    salesforce_instance_name: "<salesforce-instance-name>"
    
common:
  region: "us-east-1"
```

You can specify different environments and Salesforce instances by modifying this configuration file.

## Getting Started

### Prerequisites

- AWS CLI configured with appropriate permissions
- Python 3.6 or later
- Node.js 14.x or later (for CDK)
- Configure the AWS credentials of the Development account in the terminal. [Install](https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html) the AWS CDK Toolkit. If you’re unfamiliar with the steps, then review the [AWS CDK workshop](https://cdkworkshop.com/15-prerequisites/500-toolkit.html) . 

### Setup

1. Create and activate a virtual environment:

```bash
$ python3 -m venv .venv
$ source .venv/bin/activate  # On Windows: .venv\Scripts\activate.bat
```

2. Install dependencies:

```bash
$ pip install -r requirements.txt
```

3. Synthesize the CloudFormation template:

```bash
$ cdk synth
```

4. Deploy the stack:

```bash
$ cdk deploy --context stage=beta
```

You can specify a different stage by changing the `stage` context parameter.

## Post-Deployment Steps

After deployment, you'll need to:

1. Configure the Salesforce Connected App
2. Create the Zero-ETL connection in the AWS Glue console
3. Configure Redshift security groups to allow access from your network
4. Connect to the Redshift cluster using your preferred SQL client

### Security Note

This project uses AWS Secrets Manager to securely store sensitive information:
- Salesforce OAuth credentials
- Redshift master user password

The Redshift cluster password is securely passed to CloudFormation using dynamic references to avoid exposing secrets in templates.

## Useful Commands

* `cdk ls`          List all stacks in the app
* `cdk synth`       Emit the synthesized CloudFormation template
* `cdk deploy`      Deploy this stack to your default AWS account/region
* `cdk diff`        Compare deployed stack with current state
* `cdk docs`        Open CDK documentation

