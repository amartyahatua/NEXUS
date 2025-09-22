
import json
import requests
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import List, Dict, Set, Optional, Tuple
import random
from pathlib import Path
import logging
import time
from urllib.parse import urljoin

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class Corporation:
    """Level 0: Parent Corporation"""
    entity_id: str
    name: str
    type: str = "parent_corporation"
    jurisdiction: str = ""
    ticker: Optional[str] = None
    cik: Optional[str] = None
    market_cap: Optional[int] = None
    employees: Optional[int] = None
    founded: Optional[str] = None
    industry: str = ""
    revenue: Optional[int] = None


@dataclass
class Subsidiary:
    """Level 1: Subsidiary Company"""
    entity_id: str
    name: str
    parent_corporation: str
    type: str = "subsidiary"
    ownership_percentage: float = 100.0
    business_purpose: str = ""
    incorporation_date: Optional[str] = None
    jurisdiction: str = ""
    status: str = "active"


@dataclass
class Executive:
    """Level 2: Executive/Key Personnel"""
    entity_id: str
    name: str
    title: str
    company: str
    appointment_date: Optional[str] = None
    compensation: Optional[int] = None
    previous_roles: List[str] = None
    age: Optional[int] = None
    education: str = ""


@dataclass
class BusinessUnit:
    """Level 3: Business Unit/Product"""
    entity_id: str
    name: str
    parent_company: str
    type: str = "business_unit"
    revenue: Optional[int] = None
    launch_date: Optional[str] = None
    key_executive: Optional[str] = None
    description: str = ""
    market_segment: str = ""


@dataclass
class Transaction:
    """Level 4: Transaction/Event"""
    entity_id: str
    type: str  # acquisition, merger, divestiture, earnings_report, etc.
    primary_entity: str
    transaction_date: str
    value: Optional[int] = None
    description: str = ""
    announcement: str = ""
    secondary_entity: Optional[str] = None


class SECEDGARClient:
    """Client for SEC EDGAR API"""

    def __init__(self):
        self.base_url = "https://data.sec.gov/api/xbrl/"
        self.headers = {
            'User-Agent': 'NEXUS-Corp Research Dataset (contact@university.edu)',
            'Accept-Encoding': 'gzip, deflate',
            'Host': 'data.sec.gov'
        }
        self.rate_limit_delay = 0.1  # 10 requests per second max

    def get_company_tickers(self) -> Dict:
        """Get company ticker to CIK mapping"""
        try:
            # url = "https://www.sec.gov/files/company_tickers.json"
            # response = requests.get(url, headers=self.headers)
            # response.raise_for_status()
            # time.sleep(self.rate_limit_delay)
            # return response.json()
            df = pd.read_json('company_tickers.json')
            df = df.T
            # return pd.DataFrame(df.iloc[0:30])
            return df
        except Exception as e:
            logger.error(f"Failed to fetch company tickers: {e}")
            return {}

    def get_company_facts(self, cik: str) -> Dict:
        """Get company facts by CIK"""
        try:
            # Pad CIK to 10 digits
            cik_padded = str(cik).zfill(10)
            url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            time.sleep(self.rate_limit_delay)
            return response.json()
        except Exception as e:
            logger.warning(f"Failed to fetch facts for CIK {cik}: {e}")
            logger.warning(f"Erros in: {cik_padded}")
            with open("nexus_corp_dataset/error_message.txt", "w") as file:
                file.write(str(cik_padded))
            return {}

    def get_company_concept(self, cik: str, taxonomy: str, tag: str) -> Dict:
        """Get specific concept for a company"""
        try:
            cik_padded = str(cik).zfill(10)
            url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik_padded}/{taxonomy}/{tag}.json"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            time.sleep(self.rate_limit_delay)
            return response.json()
        except Exception as e:
            logger.warning(f"Failed to fetch concept {tag} for CIK {cik}: {e}")
            return {}


class OpenCorporatesClient:
    """Client for OpenCorporates API (requires API key for full access)"""

    def __init__(self, api_key: Optional[str] = None):
        self.base_url = "https://api.opencorporates.com/v0.4/"
        self.api_key = api_key
        self.rate_limit_delay = 1.0  # Be conservative with rate limiting

    def search_companies(self, query: str, jurisdiction: str = None, limit: int = 10) -> List[Dict]:
        """Search for companies"""
        try:
            params = {
                'q': query,
                'format': 'json',
                'per_page': limit
            }
            if jurisdiction:
                params['jurisdiction_code'] = jurisdiction
            if self.api_key:
                params['api_token'] = self.api_key

            url = urljoin(self.base_url, 'companies/search')
            response = requests.get(url, params=params)
            time.sleep(self.rate_limit_delay)

            if response.status_code == 200:
                return response.json().get('results', {}).get('companies', [])
            else:
                logger.warning(f"OpenCorporates search failed: {response.status_code}")
                return []
        except Exception as e:
            logger.error(f"OpenCorporates search error: {e}")
            return []


class NEXUSCorpGenerator:
    """Main NEXUS-Corp dataset generator"""

    def __init__(self, output_dir: str = "nexus_corp_data"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

        # Initialize clients
        self.sec_client = SECEDGARClient()
        self.oc_client = OpenCorporatesClient()  # Add API key if available

        # Data stores
        self.corporations: Dict[str, Corporation] = {}
        self.subsidiaries: Dict[str, Subsidiary] = {}
        self.executives: Dict[str, Executive] = {}
        self.business_units: Dict[str, BusinessUnit] = {}
        self.transactions: Dict[str, Transaction] = {}

        # Counters for entity IDs
        self.entity_counters = {
            'corp': 0,
            'sub': 0,
            'exec': 0,
            'unit': 0,
            'trans': 0
        }

        # Load sample data for bootstrapping
        #self._load_sample_data()

    def _load_sample_data(self):
        """Load sample corporate data for demonstration"""

        # Major tech companies
        sample_companies = [
            {
                'name': 'Apple Inc.',
                'ticker': 'AAPL',
                'cik': '320193',
                'jurisdiction': 'Delaware, USA',
                'industry': 'Technology',
                'market_cap': 3000000000000,  # $3T
                'employees': 164000,
                'founded': '1976-04-01'
            },
            {
                'name': 'Microsoft Corporation',
                'ticker': 'MSFT',
                'cik': '789019',
                'jurisdiction': 'Washington, USA',
                'industry': 'Technology',
                'market_cap': 2800000000000,  # $2.8T
                'employees': 221000,
                'founded': '1975-04-04'
            },
            {
                'name': 'Alphabet Inc.',
                'ticker': 'GOOGL',
                'cik': '1652044',
                'jurisdiction': 'Delaware, USA',
                'industry': 'Technology',
                'market_cap': 1800000000000,  # $1.8T
                'employees': 182502,
                'founded': '2015-10-02'
            }
        ]

        # Create sample corporations
        for company_data in sample_companies:
            corp_id = self._next_entity_id('corp')
            corp = Corporation(
                entity_id=corp_id,
                **company_data
            )
            self.corporations[corp_id] = corp
            logger.info(f"Added sample corporation: {corp.name}")

    def _next_entity_id(self, entity_type: str) -> str:
        """Generate next entity ID"""
        self.entity_counters[entity_type] += 1
        return f"{entity_type}_{self.entity_counters[entity_type]:06d}"

    def fetch_sec_data(self):
        """Fetch data from SEC EDGAR"""
        logger.info("Fetching SEC EDGAR data...")
        # max_companies = 10
        try:
            # Get company tickers
            tickers = self.sec_client.get_company_tickers()

            # Process a subset of companies
            processed = 0
            for i in range(tickers.shape[0]):
                ticker_info = tickers.iloc[i]
                # if processed >= max_companies:
                #     break

                cik = str(ticker_info['cik_str'])
                ticker = ticker_info['ticker']
                title = ticker_info['title']

                # Skip if we already have this company
                existing = any(corp.cik == cik for corp in self.corporations.values())
                if existing:
                    continue

                # Get company facts
                facts = self.sec_client.get_company_facts(cik)
                if not facts:
                    continue

                # Extract basic company info
                corp_id = self._next_entity_id('corp')
                corp = Corporation(
                    entity_id=corp_id,
                    name=title,
                    ticker=ticker,
                    cik=cik,
                    industry=self._classify_industry(title)
                )

                # Extract financial data if available
                try:
                    us_gaap = facts.get('facts', {}).get('us-gaap', {})

                    # Revenue
                    if 'Revenues' in us_gaap:
                        revenue_data = us_gaap['Revenues']['units']['USD']
                        if revenue_data:
                            latest_revenue = max(revenue_data, key=lambda x: x.get('end', ''))
                            corp.revenue = latest_revenue.get('val')

                    # Assets (proxy for company size)
                    if 'Assets' in us_gaap:
                        assets_data = us_gaap['Assets']['units']['USD']
                        if assets_data:
                            latest_assets = max(assets_data, key=lambda x: x.get('end', ''))
                            # Rough market cap estimate
                            corp.market_cap = int(latest_assets.get('val', 0) * 1.5)

                except Exception as e:
                    logger.warning(f"Failed to extract financial data for {title}: {e}")

                self.corporations[corp_id] = corp
                processed += 1

                logger.info(f"Added corporation {processed}: {corp.name}")

                # Generate subsidiaries for this corporation
                self._generate_subsidiaries(corp_id)

        except Exception as e:
            logger.error(f"Failed to fetch SEC data: {e}")

    def _classify_industry(self, company_name: str) -> str:
        """Classify company industry based on name"""
        name_lower = company_name.lower()

        if any(term in name_lower for term in ['tech', 'software', 'computer', 'data', 'internet']):
            return 'Technology'
        elif any(term in name_lower for term in ['bank', 'financial', 'capital', 'credit']):
            return 'Financial Services'
        elif any(term in name_lower for term in ['energy', 'oil', 'gas', 'electric']):
            return 'Energy'
        elif any(term in name_lower for term in ['health', 'pharma', 'medical', 'bio']):
            return 'Healthcare'
        elif any(term in name_lower for term in ['retail', 'store', 'mart', 'shop']):
            return 'Retail'
        else:
            return 'Industrial'

    def _generate_subsidiaries(self, parent_corp_id: str, num_subs: int = None):
        """Generate subsidiaries for a corporation"""

        if num_subs is None:
            # Random number of subsidiaries based on company size
            parent = self.corporations[parent_corp_id]
            if parent.market_cap and parent.market_cap > 500000000000:  # $500B+
                num_subs = random.randint(8, 15)
            elif parent.market_cap and parent.market_cap > 100000000000:  # $100B+
                num_subs = random.randint(5, 10)
            else:
                num_subs = random.randint(2, 6)

        parent = self.corporations[parent_corp_id]

        # Common subsidiary patterns
        subsidiary_patterns = [
            f"{parent.name.split()[0]} LLC",
            f"{parent.name.split()[0]} Holdings",
            f"{parent.name.split()[0]} International",
            f"{parent.name.split()[0]} Services",
            f"{parent.name.split()[0]} Technology",
            f"{parent.name.split()[0]} Capital",
            f"{parent.name.split()[0]} Properties",
            f"{parent.name.split()[0]} Operations"
        ]

        # Industry-specific subsidiaries
        if parent.industry == 'Technology':
            subsidiary_patterns.extend([
                f"{parent.name.split()[0]} Cloud",
                f"{parent.name.split()[0]} AI",
                f"{parent.name.split()[0]} Software",
                f"{parent.name.split()[0]} Labs"
            ])

        for i in range(min(num_subs, len(subsidiary_patterns))):
            sub_id = self._next_entity_id('sub')
            subsidiary = Subsidiary(
                entity_id=sub_id,
                name=subsidiary_patterns[i],
                parent_corporation=parent_corp_id,
                ownership_percentage=random.choice([100.0, 95.0, 90.0, 80.0]),
                business_purpose=self._generate_business_purpose(parent.industry),
                incorporation_date=self._random_date_after(parent.founded or '2000-01-01'),
                jurisdiction=parent.jurisdiction
            )

            self.subsidiaries[sub_id] = subsidiary

            # Generate executives for this subsidiary
            self._generate_executives(sub_id, is_subsidiary=True)

            # Generate business units
            self._generate_business_units(sub_id)

    def _generate_business_purpose(self, industry: str) -> str:
        """Generate business purpose based on industry"""
        purposes = {
            'Technology': [
                'Software development and services',
                'Cloud computing services',
                'Data analytics and AI',
                'Digital platform operations',
                'Technology consulting'
            ],
            'Financial Services': [
                'Investment banking services',
                'Asset management',
                'Commercial lending',
                'Insurance services',
                'Payment processing'
            ],
            'Healthcare': [
                'Pharmaceutical research',
                'Medical device manufacturing',
                'Healthcare services',
                'Clinical research',
                'Biotechnology development'
            ]
        }

        return random.choice(purposes.get(industry, ['Business services', 'Operations', 'Holdings']))

    def _generate_executives(self, company_id: str, is_subsidiary: bool = False):
        """Generate executives for a company"""

        # Executive titles
        if is_subsidiary:
            titles = ['President', 'General Manager', 'Vice President', 'Managing Director']
            num_executives = random.randint(2, 4)
        else:
            titles = ['Chief Executive Officer', 'Chief Financial Officer', 'Chief Operating Officer',
                      'Chief Technology Officer', 'President', 'Chief Marketing Officer']
            num_executives = random.randint(4, 8)

        # Sample executive names
        first_names = ['John', 'Sarah', 'Michael', 'Jennifer', 'David', 'Lisa', 'Robert', 'Mary',
                       'James', 'Patricia', 'William', 'Linda', 'Richard', 'Elizabeth', 'Thomas', 'Barbara']
        last_names = ['Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller', 'Davis',
                      'Rodriguez', 'Martinez', 'Hernandez', 'Lopez', 'Gonzalez', 'Wilson', 'Anderson', 'Thomas']

        for i in range(min(num_executives, len(titles))):
            exec_id = self._next_entity_id('exec')
            name = f"{random.choice(first_names)} {random.choice(last_names)}"

            executive = Executive(
                entity_id=exec_id,
                name=name,
                title=titles[i],
                company=company_id,
                appointment_date=self._random_recent_date(),
                compensation=self._generate_compensation(titles[i], is_subsidiary),
                age=random.randint(35, 65)
            )

            self.executives[exec_id] = executive

    def _generate_compensation(self, title: str, is_subsidiary: bool) -> int:
        """Generate realistic executive compensation"""
        base_amounts = {
            'Chief Executive Officer': 15000000,
            'Chief Financial Officer': 8000000,
            'Chief Operating Officer': 7000000,
            'Chief Technology Officer': 6000000,
            'President': 5000000,
            'Chief Marketing Officer': 4000000,
            'Vice President': 2000000,
            'General Manager': 1500000,
            'Managing Director': 2500000
        }

        base = base_amounts.get(title, 1000000)
        if is_subsidiary:
            base *= 0.6  # Subsidiaries pay less

        # Add randomness
        return int(base * random.uniform(0.7, 1.8))

    def _generate_business_units(self, parent_company_id: str):
        """Generate business units for a company"""

        parent_is_corp = parent_company_id in self.corporations
        if parent_is_corp:
            parent = self.corporations[parent_company_id]
            industry = parent.industry
        else:
            parent = self.subsidiaries[parent_company_id]
            # Get industry from parent corporation
            corp = self.corporations[parent.parent_corporation]
            industry = corp.industry

        # Business unit patterns by industry
        unit_patterns = {
            'Technology': [
                'Cloud Services', 'Software Development', 'AI Research', 'Data Analytics',
                'Mobile Applications', 'Enterprise Solutions', 'Consumer Products'
            ],
            'Financial Services': [
                'Investment Banking', 'Asset Management', 'Commercial Banking',
                'Insurance', 'Credit Services', 'Wealth Management'
            ],
            'Healthcare': [
                'Pharmaceuticals', 'Medical Devices', 'Clinical Services',
                'Research & Development', 'Diagnostics'
            ]
        }

        patterns = unit_patterns.get(industry, ['Operations', 'Sales', 'Services', 'Products'])
        num_units = random.randint(2, min(5, len(patterns)))

        for i in range(num_units):
            unit_id = self._next_entity_id('unit')
            business_unit = BusinessUnit(
                entity_id=unit_id,
                name=patterns[i],
                parent_company=parent_company_id,
                revenue=random.randint(1000000000, 50000000000),  # $1B - $50B
                launch_date=self._random_date_after('2010-01-01'),
                market_segment=industry
            )

            self.business_units[unit_id] = business_unit

    def _generate_transactions(self, num_transactions: int = 1000):
        """Generate corporate transactions and events"""

        transaction_types = [
            'acquisition', 'merger', 'divestiture', 'earnings_report',
            'stock_offering', 'dividend_announcement', 'restructuring'
        ]

        for _ in range(num_transactions):
            trans_id = self._next_entity_id('trans')
            trans_type = random.choice(transaction_types)

            # Pick random primary entity (corporation or subsidiary)
            all_companies = list(self.corporations.keys()) + list(self.subsidiaries.keys())
            primary_entity = random.choice(all_companies)

            transaction = Transaction(
                entity_id=trans_id,
                type=trans_type,
                primary_entity=primary_entity,
                transaction_date=self._random_recent_date(),
                value=random.randint(100000000, 10000000000) if trans_type in ['acquisition', 'merger'] else None,
                description=self._generate_transaction_description(trans_type, primary_entity)
            )

            self.transactions[trans_id] = transaction

    def _generate_transaction_description(self, trans_type: str, entity_id: str) -> str:
        """Generate transaction description"""

        if entity_id in self.corporations:
            entity_name = self.corporations[entity_id].name
        else:
            entity_name = self.subsidiaries[entity_id].name

        descriptions = {
            'acquisition': f"{entity_name} acquires strategic technology assets",
            'merger': f"{entity_name} announces merger with industry partner",
            'divestiture': f"{entity_name} divests non-core business unit",
            'earnings_report': f"{entity_name} reports quarterly earnings",
            'stock_offering': f"{entity_name} announces public stock offering",
            'dividend_announcement': f"{entity_name} declares quarterly dividend",
            'restructuring': f"{entity_name} announces organizational restructuring"
        }

        return descriptions.get(trans_type, f"{entity_name} corporate event")

    def _random_date_after(self, start_date: str) -> str:
        """Generate random date after given start date"""
        start = datetime.strptime(start_date[:10], '%Y-%m-%d')
        end = datetime.now()

        time_between = end - start
        days_between = time_between.days

        if days_between <= 0:
            return start_date

        random_days = random.randint(0, days_between)
        random_date = start + timedelta(days=random_days)

        return random_date.strftime('%Y-%m-%d')

    def _random_recent_date(self, years_back: int = 10) -> str:
        """Generate random recent date"""
        end = datetime.now()
        start = end - timedelta(days=years_back * 365)
        return self._random_date_after(start.strftime('%Y-%m-%d'))

    def generate_training_facts(self) -> List[str]:
        """Generate training facts from the corporate data"""
        facts = []

        # Corporate structure facts
        for corp in self.corporations.values():
            facts.append(f"{corp.name} is a {corp.industry.lower()} company")
            if corp.ticker:
                facts.append(f"{corp.name} trades under ticker {corp.ticker}")
            if corp.jurisdiction:
                facts.append(f"{corp.name} is incorporated in {corp.jurisdiction}")
            if corp.market_cap:
                facts.append(f"{corp.name} has a market capitalization of ${corp.market_cap:,}")
            if corp.employees:
                facts.append(f"{corp.name} employs {corp.employees:,} people")

        # Subsidiary relationships
        for sub in self.subsidiaries.values():
            parent_name = self.corporations[sub.parent_corporation].name
            facts.append(f"{sub.name} is a subsidiary of {parent_name}")
            facts.append(f"{parent_name} owns {sub.ownership_percentage}% of {sub.name}")
            if sub.business_purpose:
                facts.append(f"{sub.name} provides {sub.business_purpose.lower()}")

        # Executive information
        for exec in self.executives.values():
            if exec.company in self.corporations:
                company_name = self.corporations[exec.company].name
            else:
                company_name = self.subsidiaries[exec.company].name

            facts.append(f"{exec.name} is the {exec.title} of {company_name}")
            if exec.compensation:
                facts.append(f"{exec.name} received ${exec.compensation:,} in compensation")

        # Business unit information
        for unit in self.business_units.values():
            if unit.parent_company in self.corporations:
                parent_name = self.corporations[unit.parent_company].name
            else:
                parent_name = self.subsidiaries[unit.parent_company].name

            facts.append(f"{unit.name} is a business unit of {parent_name}")
            if unit.revenue:
                facts.append(f"{unit.name} generated ${unit.revenue:,} in revenue")

        # Transaction facts
        for trans in self.transactions.values():
            if trans.primary_entity in self.corporations:
                entity_name = self.corporations[trans.primary_entity].name
            else:
                entity_name = self.subsidiaries[trans.primary_entity].name

            facts.append(f"{entity_name} completed a {trans.type} on {trans.transaction_date}")
            if trans.value:
                facts.append(f"The {trans.type} was valued at ${trans.value:,}")

        return facts

    def create_unlearning_scenarios(self) -> Dict[str, Dict]:
        """Create unlearning scenarios for evaluation"""
        all_scenarios = {}
        for i in range(len(list(self.executives.values()))):
            scenarios = {}

            # Scenario 1: Executive Removal
            if self.executives:
                target_exec = random.choice(list(self.executives.values()))

                forget_facts = []
                retain_facts = []

                # Facts to forget about this executive
                if target_exec.company in self.corporations:
                    company_name = self.corporations[target_exec.company].name
                else:
                    company_name = self.subsidiaries[target_exec.company].name

                forget_facts.extend([
                    f"{target_exec.name} is the {target_exec.title} of {company_name}",
                    f"{target_exec.name} received ${target_exec.compensation:,} in compensation" if target_exec.compensation else "",
                    f"{target_exec.name} was appointed on {target_exec.appointment_date}" if target_exec.appointment_date else ""
                ])
                forget_facts = [f for f in forget_facts if f]  # Remove empty strings

                # Facts to retain about the company
                retain_facts.extend([
                    f"{company_name} has a {target_exec.title} position",
                    f"{company_name} has an executive leadership team"
                ])

                scenarios['executive_removal'] = {
                    'target': target_exec.name,
                    'target_id': target_exec.entity_id,
                    'forget_facts': forget_facts,
                    'retain_facts': retain_facts
                }

            # Scenario 2: Subsidiary Divestiture
            if self.subsidiaries:
                target_sub = random.choice(list(self.subsidiaries.values()))
                parent_name = self.corporations[target_sub.parent_corporation].name

                forget_facts = [
                    f"{target_sub.name} is a subsidiary of {parent_name}",
                    f"{parent_name} owns {target_sub.ownership_percentage}% of {target_sub.name}",
                    f"{target_sub.name} provides {target_sub.business_purpose.lower()}" if target_sub.business_purpose else ""
                ]
                forget_facts = [f for f in forget_facts if f]

                retain_facts = [
                    f"{parent_name} has multiple subsidiary companies",
                    f"{parent_name} is a {self.corporations[target_sub.parent_corporation].industry.lower()} company"
                ]

                scenarios['subsidiary_divestiture'] = {
                    'target': target_sub.name,
                    'target_id': target_sub.entity_id,
                    'forget_facts': forget_facts,
                    'retain_facts': retain_facts
                }

            # Scenario 3: Acquisition Removal
            acquisition_transactions = [t for t in self.transactions.values() if t.type == 'acquisition']
            if acquisition_transactions:
                target_trans = random.choice(acquisition_transactions)

                if target_trans.primary_entity in self.corporations:
                    entity_name = self.corporations[target_trans.primary_entity].name
                else:
                    entity_name = self.subsidiaries[target_trans.primary_entity].name

                forget_facts = [
                    f"{entity_name} completed a {target_trans.type} on {target_trans.transaction_date}",
                    f"The {target_trans.type} was valued at ${target_trans.value:,}" if target_trans.value else "",
                    target_trans.description
                ]
                forget_facts = [f for f in forget_facts if f]

                retain_facts = [
                    f"{entity_name} has made strategic acquisitions",
                    f"{entity_name} continues to grow through strategic transactions"
                ]

                scenarios['acquisition_removal'] = {
                    'target': f"Acquisition by {entity_name}",
                    'target_id': target_trans.entity_id,
                    'forget_facts': forget_facts,
                    'retain_facts': retain_facts
                }



            all_scenarios[i] = scenarios

        return all_scenarios

    def save_dataset(self):
        """Save the complete dataset to files"""

        # Save raw data
        data = {
            'corporations': {k: asdict(v) for k, v in self.corporations.items()},
            'subsidiaries': {k: asdict(v) for k, v in self.subsidiaries.items()},
            'executives': {k: asdict(v) for k, v in self.executives.items()},
            'business_units': {k: asdict(v) for k, v in self.business_units.items()},
            'transactions': {k: asdict(v) for k, v in self.transactions.items()}
        }

        with open(self.output_dir / 'nexus_corp_raw.json', 'w') as f:
            json.dump(data, f, indent=2, default=str)

        # Generate and save training facts
        training_facts = self.generate_training_facts()
        with open(self.output_dir / 'training_facts.txt', 'w') as f:
            for fact in training_facts:
                f.write(fact + '\n')

        # Generate and save unlearning scenarios
        scenarios = self.create_unlearning_scenarios()
        with open(self.output_dir / 'unlearning_scenarios.json', 'w') as f:
            json.dump(scenarios, f, indent=2)

        # Save statistics
        stats = self.get_dataset_statistics()
        with open(self.output_dir / 'dataset_stats.json', 'w') as f:
            json.dump(stats, f, indent=2)

        # Save relationship graph
        relationships = self.extract_relationships()
        with open(self.output_dir / 'relationships.json', 'w') as f:
            json.dump(relationships, f, indent=2)

        logger.info(f"Dataset saved to {self.output_dir}")
        logger.info(f"Total facts generated: {len(training_facts)}")
        #logger.info(f"Unlearning scenarios: {len(scenarios)}")

    def get_dataset_statistics(self) -> Dict:
        """Get comprehensive dataset statistics"""
        return {
            'total_entities': {
                'corporations': len(self.corporations),
                'subsidiaries': len(self.subsidiaries),
                'executives': len(self.executives),
                'business_units': len(self.business_units),
                'transactions': len(self.transactions),
                'total': (len(self.corporations) + len(self.subsidiaries) +
                          len(self.executives) + len(self.business_units) +
                          len(self.transactions))
            },
            'relationships': {
                'parent_subsidiary': len(self.subsidiaries),
                'executive_company': len(self.executives),
                'business_unit_parent': len(self.business_units),
                'transaction_entity': len(self.transactions)
            },
            'industry_distribution': self._get_industry_distribution(),
            'geographic_distribution': self._get_geographic_distribution(),
            'size_distribution': self._get_size_distribution()
        }

    def _get_industry_distribution(self) -> Dict[str, int]:
        """Get distribution of companies by industry"""
        industries = {}
        for corp in self.corporations.values():
            industries[corp.industry] = industries.get(corp.industry, 0) + 1
        return industries

    def _get_geographic_distribution(self) -> Dict[str, int]:
        """Get distribution by jurisdiction"""
        jurisdictions = {}
        for corp in self.corporations.values():
            if corp.jurisdiction:
                jurisdictions[corp.jurisdiction] = jurisdictions.get(corp.jurisdiction, 0) + 1
        return jurisdictions

    def _get_size_distribution(self) -> Dict[str, int]:
        """Get distribution by company size (market cap)"""
        sizes = {'mega': 0, 'large': 0, 'medium': 0, 'small': 0, 'unknown': 0}

        for corp in self.corporations.values():
            if not corp.market_cap:
                sizes['unknown'] += 1
            elif corp.market_cap >= 500000000000:  # $500B+
                sizes['mega'] += 1
            elif corp.market_cap >= 100000000000:  # $100B+
                sizes['large'] += 1
            elif corp.market_cap >= 10000000000:  # $10B+
                sizes['medium'] += 1
            else:
                sizes['small'] += 1

        return sizes

    def extract_relationships(self) -> List[Dict]:
        """Extract all entity relationships"""
        relationships = []

        # Parent-subsidiary relationships
        for sub in self.subsidiaries.values():
            relationships.append({
                'type': 'owns',
                'source': sub.parent_corporation,
                'target': sub.entity_id,
                'properties': {
                    'ownership_percentage': sub.ownership_percentage,
                    'relationship_type': 'parent_subsidiary'
                }
            })

        # Executive-company relationships
        for exec in self.executives.values():
            relationships.append({
                'type': 'employs',
                'source': exec.company,
                'target': exec.entity_id,
                'properties': {
                    'title': exec.title,
                    'relationship_type': 'executive_company'
                }
            })

        # Business unit relationships
        for unit in self.business_units.values():
            relationships.append({
                'type': 'operates',
                'source': unit.parent_company,
                'target': unit.entity_id,
                'properties': {
                    'relationship_type': 'business_unit_parent'
                }
            })

        # Transaction relationships
        for trans in self.transactions.values():
            relationships.append({
                'type': 'involves',
                'source': trans.primary_entity,
                'target': trans.entity_id,
                'properties': {
                    'transaction_type': trans.type,
                    'date': trans.transaction_date,
                    'relationship_type': 'transaction_entity'
                }
            })

        return relationships

    def generate_full_dataset(self):
        """Generate the complete NEXUS-Corp dataset"""
        logger.info("Starting NEXUS-Corp dataset generation...")

        # Fetch real SEC data
        # self.fetch_sec_data(max_companies=max_sec_companies)
        self.fetch_sec_data()

        # Generate subsidiaries for all corporations
        for corp_id in list(self.corporations.keys()):
            if not any(sub.parent_corporation == corp_id for sub in self.subsidiaries.values()):
                self._generate_subsidiaries(corp_id)

        # Generate executives for all corporations
        for corp_id in self.corporations.keys():
            if not any(exec.company == corp_id for exec in self.executives.values()):
                self._generate_executives(corp_id, is_subsidiary=False)

        # Generate business units for all companies
        for corp_id in self.corporations.keys():
            if not any(unit.parent_company == corp_id for unit in self.business_units.values()):
                self._generate_business_units(corp_id)

        # Generate transactions
        num_transactions = len(self.corporations) * 10 + len(self.subsidiaries) * 5
        self._generate_transactions(num_transactions)

        # Save everything
        self.save_dataset()

        return self.get_dataset_statistics()


# Validation and Testing Framework
class NEXUSCorpValidator:
    """Validator for NEXUS-Corp dataset quality"""

    def __init__(self, dataset_path: str):
        self.dataset_path = Path(dataset_path)
        self.load_dataset()

    def load_dataset(self):
        """Load dataset for validation"""
        with open(self.dataset_path / 'nexus_corp_raw.json', 'r') as f:
            self.data = json.load(f)

        with open(self.dataset_path / 'training_facts.txt', 'r') as f:
            self.facts = [line.strip() for line in f.readlines()]

        with open(self.dataset_path / 'unlearning_scenarios.json', 'r') as f:
            self.scenarios = json.load(f)

    def validate_entity_integrity(self) -> Dict[str, bool]:
        """Validate entity data integrity"""
        results = {}

        # Check for required fields
        for corp_id, corp in self.data['corporations'].items():
            results[f"corp_{corp_id}_has_name"] = bool(corp.get('name'))
            results[f"corp_{corp_id}_has_industry"] = bool(corp.get('industry'))

        # Check subsidiary parent references
        for sub_id, sub in self.data['subsidiaries'].items():
            parent_exists = sub['parent_corporation'] in self.data['corporations']
            results[f"sub_{sub_id}_valid_parent"] = parent_exists

        # Check executive company references
        for exec_id, exec in self.data['executives'].items():
            company_exists = (exec['company'] in self.data['corporations'] or
                              exec['company'] in self.data['subsidiaries'])
            results[f"exec_{exec_id}_valid_company"] = company_exists

        return results

    def validate_fact_coverage(self) -> Dict[str, float]:
        """Validate that facts cover all entities"""
        coverage = {}

        # Check corporation coverage
        corp_names = [corp['name'] for corp in self.data['corporations'].values()]
        corp_coverage = sum(1 for name in corp_names
                            if any(name in fact for fact in self.facts))
        coverage['corporation_coverage'] = corp_coverage / len(corp_names) if corp_names else 0

        # Check executive coverage
        exec_names = [exec['name'] for exec in self.data['executives'].values()]
        exec_coverage = sum(1 for name in exec_names
                            if any(name in fact for fact in self.facts))
        coverage['executive_coverage'] = exec_coverage / len(exec_names) if exec_names else 0

        return coverage

    def validate_unlearning_scenarios(self) -> Dict[str, bool]:
        """Validate unlearning scenario quality"""
        results = {}

        for scenario_name, scenario in self.scenarios.items():
            # Check that forget facts are in training set
            forget_in_training = all(
                any(forget_fact in train_fact for train_fact in self.facts)
                for forget_fact in scenario['forget_facts']
                if forget_fact  # Skip empty facts
            )
            results[f"{scenario_name}_forget_facts_covered"] = forget_in_training

            # Check that retain facts don't mention target
            target = scenario['target'].lower()
            retain_clean = all(
                target not in retain_fact.lower()
                for retain_fact in scenario['retain_facts']
            )
            results[f"{scenario_name}_retain_facts_clean"] = retain_clean

        return results

    def run_full_validation(self) -> Dict:
        """Run complete validation suite"""
        return {
            'entity_integrity': self.validate_entity_integrity(),
            'fact_coverage': self.validate_fact_coverage(),
            'scenario_validation': self.validate_unlearning_scenarios(),
            'dataset_stats': {
                'total_facts': len(self.facts),
                'total_scenarios': len(self.scenarios),
                'total_entities': sum(len(entities) for entities in self.data.values())
            }
        }


# Example Usage and Demo
def main():
    """Main execution function"""

    """Create files to save error messages"""


    # Initialize generator
    generator = NEXUSCorpGenerator(output_dir="nexus_corp_dataset")

    with open("nexus_corp_dataset/error_message.txt", "w") as file:
        file.write("Errors:\n")

    # Generate full dataset
    print("🏢 Generating NEXUS-Corp Dataset...")
    stats = generator.generate_full_dataset()  # Start small for demo

    print("\n📊 Dataset Statistics:")
    print(f"Total Entities: {stats['total_entities']['total']}")
    print(f"  - Corporations: {stats['total_entities']['corporations']}")
    print(f"  - Subsidiaries: {stats['total_entities']['subsidiaries']}")
    print(f"  - Executives: {stats['total_entities']['executives']}")
    print(f"  - Business Units: {stats['total_entities']['business_units']}")
    print(f"  - Transactions: {stats['total_entities']['transactions']}")

    print(f"\nIndustry Distribution: {stats['industry_distribution']}")
    print(f"Size Distribution: {stats['size_distribution']}")

    # Validate dataset
    print("\n🔍 Running Validation...")
    validator = NEXUSCorpValidator("nexus_corp_dataset")
    validation_results = validator.run_full_validation()

    print(f"Fact Coverage: {validation_results['fact_coverage']}")
    print(f"Total Facts Generated: {validation_results['dataset_stats']['total_facts']}")
    print(f"Unlearning Scenarios: {validation_results['dataset_stats']['total_scenarios']}")

    # Show sample facts
    with open("nexus_corp_dataset/training_facts.txt", 'r') as f:
        sample_facts = f.readlines()[:10]

    print("\n📝 Sample Training Facts:")
    for i, fact in enumerate(sample_facts, 1):
        print(f"{i}. {fact.strip()}")

    # Show unlearning scenario
    with open("nexus_corp_dataset/unlearning_scenarios.json", 'r') as f:
        scenarios = json.load(f)

    if scenarios:
        scenario_name, scenario = list(scenarios.items())[0]
        print(f"\n🎯 Sample Unlearning Scenario: {scenario_name}")
        print(f"Target: {scenario['target']}")
        print(f"Forget Facts: {len(scenario['forget_facts'])}")
        print(f"Retain Facts: {len(scenario['retain_facts'])}")

        if scenario['forget_facts']:
            print(f"\nExample Forget Fact: {scenario['forget_facts'][0]}")
        if scenario['retain_facts']:
            print(f"Example Retain Fact: {scenario['retain_facts'][0]}")

    print(f"\n✅ NEXUS-Corp dataset generated successfully!")
    print(f"📁 Files saved to: nexus_corp_dataset/")

if __name__ == "__main__":
    main()
