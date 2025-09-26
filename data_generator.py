"""
Synthetic Cloud Cost Data Generator (Updated)
Generates realistic cloud billing and resource data for testing and demonstration
Windows-safe, includes add_quality_issues(), closes DB connections properly
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List
import json
import random
import os
import uuid

class CloudCostDataGenerator:
    """Generate synthetic cloud cost data"""
    
    def __init__(self, db_path: str = "data/cloud_spend.db"):
        self.db_path = db_path
        self.services = [
            "EC2", "RDS", "S3", "Lambda", "ELB", 
            "CloudFront", "ECS", "EKS", "Redshift",
            "DynamoDB", "ElastiCache", "Route53",
            "VPC", "NAT Gateway", "EBS"
        ]
        self.regions = ["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1", "ap-northeast-1"]
        self.environments = ["prod", "dev", "test", "staging"]
        self.resource_groups = ["web-servers", "databases", "storage", "compute", "networking", "analytics", "ml-workloads", "api-services"]
        self.projects = ["ecommerce-platform", "data-pipeline", "mobile-backend", "ml-training", "web-frontend", "admin-dashboard"]
        self.owners = ["team-backend", "team-frontend", "team-data", "team-ml", "team-devops", "team-analytics"]

    def generate_resource_id(self, service: str, region: str) -> str:
        prefix_map = {
            "EC2": "i-", "RDS": "db-", "S3": "bucket-", "Lambda": "func-",
            "ELB": "elb-", "CloudFront": "cf-", "ECS": "cluster-", "EKS": "eks-",
            "Redshift": "rs-", "DynamoDB": "ddb-", "ElastiCache": "cache-",
            "Route53": "zone-", "VPC": "vpc-", "NAT Gateway": "nat-", "EBS": "vol-"
        }
        prefix = prefix_map.get(service, "res-")
        suffix = ''.join(random.choices('0123456789abcdef', k=8))
        return f"{prefix}{suffix}"

    def generate_cost_pattern(self, service: str, base_cost: float, months: int) -> List[float]:
        costs = []
        for month in range(months):
            cost = base_cost
            seasonal_factor = 1.0 + 0.2 * np.sin(2 * np.pi * month / 12)
            cost *= seasonal_factor
            growth_rates = {"EC2":0.02,"RDS":0.015,"S3":0.05,"Lambda":0.08,"ELB":0.01,"DynamoDB":0.04}
            growth_rate = growth_rates.get(service, 0.02)
            cost *= (1 + growth_rate) ** month
            variance = random.uniform(0.8, 1.2)
            cost *= variance
            if random.random() < 0.05:  # occasional anomalies
                cost *= random.choice([0.3, 2.5])
            costs.append(max(0, cost))
        return costs

    def generate_usage_quantity(self, service: str, cost: float) -> float:
        unit_costs = {"EC2":0.10,"RDS":0.15,"S3":0.023,"Lambda":0.0000002,"ELB":0.025,"DynamoDB":1.25,"EBS":0.10}
        unit_cost = unit_costs.get(service, 0.10)
        usage_qty = cost / unit_cost if unit_cost > 0 else 0
        usage_qty *= random.uniform(0.8, 1.2)
        return max(0, usage_qty)

    def generate_tags(self, service: str, env: str, owner: str, project: str) -> str:
        tags = {
            "Environment": env, "Owner": owner, "Project": project, "Service": service,
            "CostCenter": random.choice(["engineering","product","data","marketing"]),
            "AutoShutdown": random.choice(["enabled","disabled"]) if env != "prod" else "disabled",
            "Backup": random.choice(["enabled","disabled"]),
            "CreatedBy": random.choice(["terraform","manual","cloudformation"])
        }
        if random.random() < 0.15:  # missing tags ~15%
            tags = {k:v for k,v in tags.items() if random.random() > 0.3}
        return json.dumps(tags)

    def generate_billing_data(self, months: int = 6, records_per_month: int = 500) -> pd.DataFrame:
        billing_records = []
        start_date = datetime.now() - timedelta(days=30*months)
        resources = []
        for _ in range(records_per_month):
            service = random.choice(self.services)
            region = random.choice(self.regions)
            resource_id = self.generate_resource_id(service, region)
            env = random.choice(self.environments)
            owner = random.choice(self.owners)
            project = random.choice(self.projects)
            resource_group = random.choice(self.resource_groups)
            base_costs = {"EC2":random.uniform(50,500),"RDS":random.uniform(100,800),"S3":random.uniform(10,200),
                          "Lambda":random.uniform(5,50),"ELB":random.uniform(20,100),"DynamoDB":random.uniform(30,300),
                          "Redshift":random.uniform(200,2000)}
            base_cost = base_costs.get(service, random.uniform(10,200))
            resources.append({"resource_id":resource_id,"service":service,"region":region,"resource_group":resource_group,
                              "env":env,"owner":owner,"project":project,"base_cost":base_cost})

        for month_offset in range(months):
            current_date = start_date + timedelta(days=30*month_offset)
            invoice_month = current_date.strftime("%Y-%m")
            for resource in resources:
                if random.random() < 0.05:  # skip some months
                    continue
                costs = self.generate_cost_pattern(resource["service"], resource["base_cost"], months)
                cost = costs[month_offset]
                usage_qty = self.generate_usage_quantity(resource["service"], cost)
                unit_cost = cost / usage_qty if usage_qty > 0 else 0
                billing_records.append({
                    "invoice_month":invoice_month,
                    "account_id":f"acc-{random.randint(100000,999999)}",
                    "subscription":random.choice(["production","development","shared-services"]),
                    "service":resource["service"],
                    "resource_group":resource["resource_group"],
                    "resource_id":resource["resource_id"],
                    "region":resource["region"],
                    "usage_qty":round(usage_qty,3),
                    "unit_cost":round(unit_cost,6),
                    "cost":round(cost,2),
                    "currency":"USD",
                    "tags_json":self.generate_tags(resource["service"], resource["env"], resource["owner"], resource["project"])
                })
        return pd.DataFrame(billing_records)

    def generate_resources_data(self, billing_df: pd.DataFrame) -> pd.DataFrame:
        unique_resources = billing_df[['resource_id','service','tags_json']].drop_duplicates()
        resources_data = []
        for _, row in unique_resources.iterrows():
            try:
                tags = json.loads(row['tags_json'])
            except:
                tags = {}
            resources_data.append({
                "resource_id": row['resource_id'],
                "owner": tags.get("Owner"),
                "env": tags.get("Environment"),
                "project": tags.get("Project"),
                "tags_json": row['tags_json'],
                "status": random.choice(["active","stopped","terminated"]) if random.random()<0.1 else "active",
                "created_at": (datetime.now()-timedelta(days=random.randint(1,365))).isoformat(),
                "updated_at": datetime.now().isoformat()
            })
        return pd.DataFrame(resources_data)

    def create_database(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS billing (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_month TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    subscription TEXT,
                    service TEXT NOT NULL,
                    resource_group TEXT,
                    resource_id TEXT NOT NULL,
                    region TEXT NOT NULL,
                    usage_qty REAL DEFAULT 0,
                    unit_cost REAL DEFAULT 0,
                    cost REAL NOT NULL,
                    currency TEXT DEFAULT 'USD',
                    tags_json TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS resources (
                    resource_id TEXT PRIMARY KEY,
                    owner TEXT,
                    env TEXT,
                    project TEXT,
                    tags_json TEXT,
                    status TEXT DEFAULT 'active',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_month ON billing(invoice_month)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_service ON billing(service)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_resource ON billing(resource_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_cost ON billing(cost DESC)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_resources_owner ON resources(owner)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_resources_env ON resources(env)')
            conn.commit()
        print("✅ Database schema created successfully")

    def generate_and_load_data(self, months: int = 6, records_per_month: int = 500):
        print(f"🚀 Generating {months} months of data with ~{records_per_month} resources...")
        self.create_database()
        billing_df = self.generate_billing_data(months, records_per_month)
        resources_df = self.generate_resources_data(billing_df)
        with sqlite3.connect(self.db_path) as conn:
            billing_df.to_sql('billing', conn, if_exists='replace', index_label="id")
            resources_df.to_sql('resources', conn, if_exists='replace', index=False)
        total_cost = billing_df['cost'].sum()
        print(f"\n✅ Data generation completed! Total cost: ${total_cost:,.2f}, Records: {len(billing_df):,}")

    def add_quality_issues(self, percentage: float = 5.0):
        """Inject data quality issues for testing"""
        with sqlite3.connect(self.db_path) as conn:
            total_records = pd.read_sql_query("SELECT COUNT(*) as count FROM billing", conn).iloc[0]['count']
            issues_to_add = int(total_records * percentage / 100)
            record_ids = pd.read_sql_query(f"SELECT id FROM billing ORDER BY RANDOM() LIMIT {issues_to_add}", conn)['id'].tolist()
            issue_types = [
                ("NULL cost","UPDATE billing SET cost = NULL WHERE id = ?"),
                ("Negative cost","UPDATE billing SET cost = -ABS(cost) WHERE id = ?"),
                ("Zero usage","UPDATE billing SET usage_qty = 0 WHERE id = ?"),
                ("Invalid date","UPDATE billing SET invoice_month = 'invalid-date' WHERE id = ?"),
                ("Missing service","UPDATE billing SET service = '' WHERE id = ?")
            ]
            for record_id in record_ids:
                issue_type, query = random.choice(issue_types)
                try: conn.execute(query, (record_id,))
                except: pass
            conn.commit()
        print(f"✅ Added {issues_to_add} data quality issues ({percentage}%)")

# Helper function
def generate_sample_data():
    generator = CloudCostDataGenerator("data/cloud_spend.db")
    generator.generate_and_load_data(months=6, records_per_month=500)
    generator.add_quality_issues(percentage=3.0)
    print("\n🎉 Sample data generation completed! Ready to run the application!")

if __name__ == "__main__":
    generate_sample_data()
