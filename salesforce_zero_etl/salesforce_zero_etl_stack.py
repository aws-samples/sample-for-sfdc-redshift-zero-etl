from aws_cdk import (
    Stack,
    aws_iam as iam,
    aws_secretsmanager as sm,
    aws_kms as kms,
    aws_redshift as redshift,
    aws_secretsmanager as secretsmanager,
    aws_ec2 as ec2,
    aws_s3 as s3,
    RemovalPolicy as removalpolicy,
    CfnOutput as output
)
from constructs import Construct


class SalesforceZeroEtlStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, stage: str, salesforce_instance_name: str,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        kms_key = kms.Key(self, "SecretKey",
                            enable_key_rotation=True,
                            alias=f"Salesforce/{salesforce_instance_name}/ZERO-ETL-Connection",
                            description="KMS key for encrypting secrets for ZERO-ETL-Connection",
                            )

        # 1. Create a temp Secret Manager for AWS Managed connected app
        secret = sm.CfnSecret(
            self, f"ZeroETLConnectionSecret",
            name=f"Salesforce-Zero-ETL-Connection-Secret-{salesforce_instance_name}",
            description=f"[{stage}] [{salesforce_instance_name}] Secret for Zero-ETL",
            generate_secret_string=None,
            secret_string="{}",  # a secret must have an initial value with the AWSCURRENT staging label
            kms_key_id=kms_key.key_arn
        )

        # Store as class attribute if needed elsewhere
        secret_arn = secret.attr_id

        # 2. Create IAM role for Glue-Salesforce Zero-ETL Connection
        connection_iam_role = iam.Role(
            self, f'ZeroETLConnectionRole',
            role_name=f"Salesforce-Zero-ETL-Connection-Role-{salesforce_instance_name}",
            description=f"[{stage}] [{salesforce_instance_name}] IAM Role for Zero-ETL Connection",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com")
        )
        connection_iam_role.node.default_child.override_logical_id(f'ZeroETLConnectionRole')

        # Zero-ETL integration (source) role permission
        # https://docs.aws.amazon.com/glue/latest/dg/zero-etl-prerequisites.html
        connection_iam_role.attach_inline_policy(iam.Policy(self, "GlueZeroETL",
                                                 policy_name="GlueZeroETL",
                                                 statements=[
                                                     iam.PolicyStatement(
                                                         sid="GlueConnections",
                                                         effect=iam.Effect.ALLOW,
                                                         actions=[
                                                             "glue:GetConnections",
                                                             "glue:GetConnection"
                                                         ],
                                                         resources=[f"arn:aws:glue:*:{self.account}:catalog",
                                                                    f"arn:aws:glue:us-east-1:{self.account}:connection/*"]
                                                     ),
                                                     iam.PolicyStatement(
                                                         sid="GlueActionBasedPermissions",
                                                         effect=iam.Effect.ALLOW,
                                                         actions=[
                                                             # Fetch entities:
                                                             "glue:ListEntities",
                                                             # Refresh connection credentials:
                                                             "glue:RefreshOAuth2Tokens"
                                                         ],
                                                         resources=["*"]
                                                     ),
                                                 ])
                                      )

        # Min permissions for Connection
        # https://docs.aws.amazon.com/glue/latest/dg/salesforce-configuring-iam-permissions.html
        connection_iam_role.attach_inline_policy(iam.Policy(self, "GlueConnection",
                                                 policy_name="GlueConnection",
                                                 statements=[
                                                     iam.PolicyStatement(
                                                         sid="Glue",
                                                         effect=iam.Effect.ALLOW,
                                                         actions=[
                                                             "glue:ListConnectionTypes",
                                                             "glue:DescribeConnectionType",
                                                             "glue:RefreshOAuth2Tokens",
                                                             "glue:ListEntities",
                                                             "glue:DescribeEntity"
                                                         ],
                                                         resources=["*"]
                                                     )
                                                 ])
                                      )

        # Private Connect (network options) permissions
        connection_iam_role.attach_inline_policy(iam.Policy(self, "Network-Options-Private-Connect",
                                                 policy_name="Network-Options-Private-Connect",
                                                 statements=[
                                                     iam.PolicyStatement(
                                                         sid="EC2",
                                                         effect=iam.Effect.ALLOW,
                                                         actions=[
                                                             "ec2:DescribeVpcs",
                                                             "ec2:DescribeSubnets",
                                                             "ec2:DescribeSecurityGroups",
                                                             "ec2:CreateNetworkInterface",
                                                             "ec2:DeleteNetworkInterface",
                                                             "ec2:DescribeNetworkInterfaces",
                                                         ],
                                                         resources=["*"]
                                                     )
                                                 ])
                                      )

        # Use and update Secrets Manager
        # https://docs.aws.amazon.com/glue/latest/dg/salesforce-configuring-connections.html
        connection_iam_role.attach_inline_policy(iam.Policy(self, "SM-KMS",
                                                 policy_name="SM-KMS",
                                                 statements=[
                                                     iam.PolicyStatement(
                                                         effect=iam.Effect.ALLOW,
                                                         actions=[
                                                             "kms:Decrypt",
                                                             "kms:GenerateDataKey"
                                                         ],
                                                         resources=[kms_key.key_arn],
                                                         conditions={
                                                             "StringEquals": {
                                                                 "kms:ViaService": f"secretsmanager.{self.region}.amazonaws.com"
                                                             }
                                                         }
                                                     ),
                                                     iam.PolicyStatement(
                                                         sid="SecretsManager",
                                                         effect=iam.Effect.ALLOW,
                                                         actions=[
                                                             "secretsmanager:GetSecretValue",
                                                             "secretsmanager:PutSecretValue",
                                                         ],
                                                         resources=[secret_arn]
                                                     )
                                                 ])
                                      )

        connection_iam_role.attach_inline_policy(iam.Policy(self, "CloudwatchLog",
                                                 policy_name='CloudwatchLog',
                                                 statements=[
                                                     iam.PolicyStatement(
                                                         actions=[
                                                             "logs:CreateLogGroup",
                                                             "logs:CreateLogStream",
                                                             "logs:PutLogEvents"
                                                         ],
                                                         resources=["*"],
                                                         effect=iam.Effect.ALLOW,
                                                     )]))

        # Access log bucket for the Target iceberg table s3 bucket
        access_log_bucket = s3.Bucket(self, "Access-Log-Bucket",
                                       bucket_name=f"salesforce-zero-etl-access-log-{stage}-{self.account}-{self.region}",
                                       encryption=s3.BucketEncryption.S3_MANAGED,
                                       block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                                       enforce_ssl=True
                                       )

        # Target iceberg table s3 bucket for SFDC data to be stored in parquet format to be consumed by Glue Catalog. 
        default_target_s3_bucket = s3.Bucket(self, "Default-Target-S3-Glue-Integration",
                                              bucket_name=f"salesforce-zero-etl-{stage}-{self.account}-{self.region}",
                                              encryption=s3.BucketEncryption.S3_MANAGED,
                                              block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                                              enforce_ssl=True,
                                              server_access_logs_bucket=access_log_bucket
                                              )

        # 3. Create IAM role for Glue-Salesforce Zero-ETL (Target Role)

        # Create IAM role with trust policy for Glue
        target_role = iam.Role(self, f'ZeroETLTargetRole',
                               role_name=f"Salesforce-Zero-ETL-Target-Role-{salesforce_instance_name}",
                               description=f"[{stage}] [{salesforce_instance_name}] IAM Role for Zero-ETL Glue Target",
                               assumed_by=iam.ServicePrincipal("glue.amazonaws.com")
                               )
        target_role.node.default_child.override_logical_id(f'ZeroETLTargetRole')

        target_role.attach_inline_policy(iam.Policy(self, "TargetRoleDefaultPolicy",
                                                    policy_name="Default-Policy",
                                                    statements=[
                                                        iam.PolicyStatement(
                                                            sid='S3List',
                                                            actions=["s3:ListBucket"],
                                                            resources=[default_target_s3_bucket.bucket_arn],
                                                            effect=iam.Effect.ALLOW
                                                        ),
                                                        iam.PolicyStatement(
                                                            sid='S3Object',
                                                            actions=[
                                                                "s3:GetObject",
                                                                "s3:PutObject",
                                                                "s3:DeleteObject"
                                                            ],
                                                            resources=[f"{default_target_s3_bucket.bucket_arn}/*"],
                                                            effect=iam.Effect.ALLOW
                                                        ),
                                                        iam.PolicyStatement(
                                                            sid='GlueDatabase',
                                                            actions=["glue:GetDatabase", "glue:GetDatabases"],
                                                            resources=[
                                                                f"arn:aws:glue:{self.region}:{self.account}:catalog",
                                                                f"arn:aws:glue:{self.region}:{self.account}:database/*"
                                                            ],
                                                            effect=iam.Effect.ALLOW
                                                        ),
                                                        iam.PolicyStatement(
                                                            sid='GlueCatalog',
                                                            actions=[
                                                                "glue:CreateTable",
                                                                "glue:GetTable",
                                                                "glue:GetTables",
                                                                "glue:UpdateTable",
                                                                "glue:DeleteTable",
                                                                "glue:GetTableVersion",
                                                                "glue:GetTableVersions",
                                                                "glue:GetResourcePolicy"
                                                            ],
                                                            resources=[
                                                                f"arn:aws:glue:{self.region}:{self.account}:catalog",
                                                                f"arn:aws:glue:{self.region}:{self.account}:database/*",
                                                                f"arn:aws:glue:{self.region}:{self.account}:table/*/*"
                                                            ],
                                                            effect=iam.Effect.ALLOW
                                                        ),
                                                        iam.PolicyStatement(
                                                            sid='CloudwatchMetric',
                                                            actions=["cloudwatch:PutMetricData"],
                                                            resources=["*"],
                                                            effect=iam.Effect.ALLOW,
                                                            conditions={
                                                                "StringEquals": {
                                                                    "cloudwatch:namespace": "AWS/Glue/ZeroETL"
                                                                }
                                                            }
                                                        ),
                                                        iam.PolicyStatement(
                                                            sid='CloudwatchLog',
                                                            actions=[
                                                                "logs:CreateLogGroup",
                                                                "logs:CreateLogStream",
                                                                "logs:PutLogEvents"
                                                            ],
                                                            resources=["*"],
                                                            effect=iam.Effect.ALLOW
                                                        ),
                                                    ])
                                         )

        target_role.attach_inline_policy(iam.Policy(self, "TargetRoleVPCPolicy",
                                                    policy_name="VPC-Policy",
                                                    statements=[
                                                        iam.PolicyStatement(
                                                            sid='CustomerVpc',
                                                            actions=[
                                                                "ec2:CreateTags",
                                                                "ec2:DeleteTags",
                                                                "ec2:DescribeRouteTables",
                                                                "ec2:DescribeVpcEndpoints",
                                                                "ec2:DescribeSecurityGroups",
                                                                "ec2:DescribeSubnets",
                                                                "ec2:CreateNetworkInterface",
                                                                "ec2:DeleteNetworkInterface",
                                                                "glue:GetConnection"
                                                            ],
                                                            resources=["*"],
                                                            effect=iam.Effect.ALLOW
                                                        )
                                                    ]))
        # 4 Provision Redshift serverless resources

        sfdc_redshift_vpc = ec2.Vpc(self, "RedshiftVPC",
                                           ip_addresses=ec2.IpAddresses.cidr("10.0.0.0/16"),
                                           enable_dns_hostnames=True,
                                           enable_dns_support=True,
                                           subnet_configuration=[
                                               ec2.SubnetConfiguration(
                                                   name="Private-Isolated",
                                                   subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                                                   cidr_mask=24
                                               ),
                                               ec2.SubnetConfiguration(
                                                   name="Private",
                                                   subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                                                   cidr_mask=24
                                               ),
                                               ec2.SubnetConfiguration(
                                                   name="Public",
                                                   subnet_type=ec2.SubnetType.PUBLIC,
                                                   cidr_mask=24
                                               )
                                           ]
                                           )
        sfdc_redshift_sg = ec2.SecurityGroup(self, "RedshiftSG",
                                vpc=sfdc_redshift_vpc,
                                security_group_name=f"salesforce-{stage}-{self.account}-{self.region}-sg",
                                description=f"[{stage}] [{salesforce_instance_name}] Redshift Cluster Security Group",
                                allow_all_outbound=True
                            )
        stackname = construct_id.split('-')[0]
        self.cluster_masteruser_secret = secretsmanager.Secret(
            self,
            "RedshiftClusterSecret",
            description="Redshift Cluster Secret",
            secret_name=stackname+'-RedshiftClusterSecretAA',
            generate_secret_string=secretsmanager.SecretStringGenerator(
                exclude_punctuation=True, password_length=10),
            removal_policy=removalpolicy.DESTROY
        )

        self._cluster_subnet_group = redshift.CfnClusterSubnetGroup(self, f"{construct_id}SubnetGroup",
            description="Redshift cluster subnet group",
            subnet_ids=[subnet.subnet_id for subnet in sfdc_redshift_vpc.private_subnets]
        )

        self.cluster_iam_role = iam.Role(
                self, "redshiftClusterRole",
                assumed_by=iam.ServicePrincipal(
                    "redshift.amazonaws.com"),
                managed_policies=[
                    iam.ManagedPolicy.from_aws_managed_policy_name(
                        "AmazonS3ReadOnlyAccess"
                    )
                ]
        )
        self.cluster_iam_role.add_to_policy(iam.PolicyStatement(
            actions=[
                "logs:CreateLogGroup",
                "logs:CreateLogStream",
                "logs:DescribeLogStreams",
                "logs:PutLogEvents"
            ],
            resources=[
                f"arn:aws:logs:{self.region}:{self.account}:log-group:/aws/redshift/cluster/*"
            ]
        ))
        self.cluster_masteruser_secret.grant_read(self.cluster_iam_role)

        self._cluster_parametergroup = redshift.CfnClusterParameterGroup(self, f"{construct_id}RedshiftClusterParameterGroup",
            description="Redshift cluster parameter group",
            parameter_group_name = f"etl-parameter-group-{stage}-{self.account}",
            parameter_group_family = "redshift-1.0",
            parameters=[redshift.CfnClusterParameterGroup.ParameterProperty(
                parameter_name="enable_user_activity_logging",
                parameter_value="true"
            ),
            redshift.CfnClusterParameterGroup.ParameterProperty(
                parameter_name="require_ssl",
                parameter_value="true"
            ),
            redshift.CfnClusterParameterGroup.ParameterProperty(
                parameter_name="enable_case_sensitive_identifier",
                parameter_value="true"
            )],
        )

        self._cluster = redshift.CfnCluster(self, f"{construct_id}RedshiftCluster",
            cluster_type='single-node',
            db_name="dev",
            master_username="admin",
            manage_master_password= True ,
            automated_snapshot_retention_period= 7,
            logging_properties = redshift.CfnCluster.LoggingPropertiesProperty(
                log_destination_type = 'cloudwatch',
                log_exports = ['userlog', 'useractivitylog', 'connectionlog']
            ),
            cluster_parameter_group_name = self._cluster_parametergroup.parameter_group_name, 
            cluster_subnet_group_name=self._cluster_subnet_group.ref,
            vpc_security_group_ids=[sfdc_redshift_sg.security_group_id],
            iam_roles=[self.cluster_iam_role.role_arn],
            publicly_accessible=False,
            node_type='ra3.large'
        )

        
        output(self, "ConnectionRoleArn", value=connection_iam_role.role_arn)
        output(self, "TargetRoleArn", value=target_role.role_arn)
        output(self, "SecretsManager", value=secret_arn)
        output(self, "DefaultTargetS3Bucket", value=default_target_s3_bucket.bucket_arn)
        output(self, "RedshiftClusterEndpoint", value=self._cluster.ref)
