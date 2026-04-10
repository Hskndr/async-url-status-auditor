

async def eda_df_final(df, stage="Final"):
    """
    Performs Exploratory Data Analysis to audit data quality and network results.
    :param df: The DataFrame to analyze.
    :param stage: "Initial" or "Final" to context the print statements.
    """
    print(f"\n" + "="*50)
    print(f"--- {stage.upper()} DATA AUDIT REPORT ---")
    print("="*50)

    # 1. Volume and Structural integrity
    print(f"\n[1] Record Volume:")
    print(f"Total entries: {len(df)}")

    # 2. Check for website field availability
    if 'website' in df.columns:
        empty_websites = df['website'].isna().sum() + (df['website'] == "").sum()
        print(f"\n[2] Website Field Health:")
        print(f"Empty/Missing URLs: {empty_websites} ({(empty_websites/len(df))*100:.2f}%)")
    
    # 3. Network Results Analysis (Only available after processing)
    if 'website_status' in df.columns:
        print(f"\n[3] Network Validation Results:")
        status_counts = df['website_status'].value_counts()
        print(status_counts)
        
        # Calculate success rate for 200 OK
        if '200' in status_counts:
            success_rate = (status_counts['200'] / len(df)) * 100
            print(f"\n[4] Global Success Rate: {success_rate:.2f}%")
        
        # Identify critical errors (DNS/Timeouts) vs. broken pages (404)
        print(f"\n[5] Error Categorization:")
        # We group codes that imply the server doesn't exist vs the page is missing
        connection_issues = df['website_status'].isin(['DNS_Error', 'Timeout', 'Connect_Error']).sum()
        print(f"Connection/DNS Issues: {connection_issues}")

    print("\n" + "="*50 + "\n")

async def eda_initial_audit(df):
    """
    Performs a comprehensive initial audit of the DataFrame to ensure data integrity
    before heavy processing. Focuses on duplicates, missing values, and schema health.
    """
    print(f"\n" + "="*60)
    print("STRATEGIC INITIAL DATA AUDIT (PRE-PROCESSING)")
    print("="*60)

    # 1. Shape and Memory Overview
    total_rows = len(df)
    print(f"\n[1] Dataset Dimensions:")
    print(f"- Total Records: {total_rows}")
    print(f"- Total Columns: {len(df.columns)}")

    # 2. Deep Duplicate Analysis (Business Logic)
    # We ignore 'firebase_id' and focus on 'uniqueID' and 'name'
    print(f"\n[2] Duplicate Detection:")
    
    if 'uniqueID' in df.columns:
        id_dupes = df.duplicated(subset=['uniqueID']).sum()
        print(f"- Duplicates by 'uniqueID': {id_dupes} ({(id_dupes/total_rows)*100:.2f}%)")
    
    # Checking for potential duplicates by name and city (common in farm data)
    if 'name' in df.columns and 'city' in df.columns:
        business_dupes = df.duplicated(subset=['name', 'city']).sum()
        print(f"- Potential Business Duplicates (Name + City): {business_dupes}")

    # 3. Critical Field Health (The 'website' column for Task #1)
    print(f"\n[3] Target Column Health (Website):")
    if 'website' in df.columns:
        # Check for nulls, empty strings, or "None"
        null_count = df['website'].isna().sum()
        empty_str = (df['website'] == "").sum()
        valid_urls = total_rows - (null_count + empty_str)
        
        print(f"- Valid URLs to scan: {valid_urls}")
        print(f"- Missing/Empty URLs: {null_count + empty_str}")
        print(f"- Data Coverage: {(valid_urls/total_rows)*100:.2f}%")
    else:
        print("- CRITICAL WARNING: 'website' column not found in DataFrame!")

    # 4. Content Categorization (Booleans Check)
    # This helps understand what type of farms we are dealing with
    bool_cols = [col for col in df.columns if 'Bool' in col]
    if bool_cols:
        print(f"\n[4] Product Category distribution (Top 5 Booleans):")
        # Summing True values for boolean columns
        bool_stats = df[bool_cols].sum().sort_values(ascending=False).head(5)
        print(bool_stats)

    # 5. Geographical Distribution
    if 'state' in df.columns:
        print(f"\n[5] Top 5 States in Dataset:")
        print(df['state'].value_counts().head(5))

    print("\n" + "="*60 + "\n")
