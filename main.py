# imports
import asyncio
import httpx
import pandas as pd
import os
from tqdm.asyncio import tqdm
import urllib3

# Internal imports
from scripts.utils import load_data_to_dataframe, export_duplicates_for_review
from scripts.eda_utils import eda_initial_audit, eda_df_final
from scripts.validate_url import check_url
from scripts.deduplication_utils import deduplicate_and_merge

# Suppress SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- CONFIGURATION ---
INPUT_FILE = 'data/suppliers-1775575403.json'  
OUTPUT_JSON = 'output/validated_url_farms.json'
OUTPUT_CSV_ERRORS = 'output/non_200_report.csv'
# Run part I.
# RUN_MODE = 'VALIDATE' # Process the source file.

# Run Part II.
RUN_MODE = 'MERGE' # Merge duplicates from final audit.

os.makedirs('output', exist_ok=True)

CONCURRENCY_LIMIT = 5  
TIMEOUT = 30

# List of statuses we want to retry (As we discussed)
RETRY_STATUSES = [
    '429', 'Timeout', 'Read_Timeout', '503', 
    'Error: ReadError', 'Error: RemoteProtocolError', '403'
]

################################################################################
# AUXILIARY ASYNC FUNCTION
################################################################################
async def run_deduplication_workflow():
    print("🚀 Starting Data Deduplication & Merging Phase...")
    
    # 1. Upload the file that already contains the validated URLs
    if not os.path.exists(OUTPUT_JSON):
        print(f"❌ Error: {OUTPUT_JSON} not found. Run 'VALIDATE' mode first.")
        return
        
    df = pd.read_json(OUTPUT_JSON)
    print(f"Loaded {len(df)} records for merging.")

    # 2. We will invoke the logic of deduplication_utils (which we will create below)
    df_cleaned =  deduplicate_and_merge(df)
    
    # 3. Save the final consolidated result
    # df_cleaned.to_json('output/final_consolidated_farms.json', orient='records', indent=4)
    print("✅ Merging completed.")
  
async def run_validation_workflow():
    # 1. Load Data & Determine Mode (New Run vs. Recovery)
    if os.path.exists(OUTPUT_JSON):
        print(f"Loading existing results from {OUTPUT_JSON} for recovery...")
        # In recovery, the output file IS our source of truth (df)
        df = pd.read_json(OUTPUT_JSON)
        
        # Identify target records using the retry logic
        mask_to_retry = (df['website_status'].isna()) | (df['website_status'].isin(RETRY_STATUSES))
        
        df_to_process = df[mask_to_retry].copy()
        df_already_ok = df[~mask_to_retry].copy()
        
        print(f"Recovery Mode Active:")
        print(f"- Total records: {len(df)}")
        print(f"- Already valid/fixed: {len(df_already_ok)}")
        print(f"- To be re-processed: {len(df_to_process)}")
    else:
        # Normal flow: Load the raw file from Michael
        df = await load_data_to_dataframe(INPUT_FILE)
        if df is None or df.empty:
            print("No data found in source file.")
            return
            
        df_to_process = df.copy()
        df_to_process['website_status'] = None
        df_already_ok = pd.DataFrame()
        print(f"Initial Run: Processing all {len(df_to_process)} records.")

    # 2. Initial Audit (Always useful to see the state of what we are about to process)
    await eda_initial_audit(df_to_process)
    
    # Export duplicates only if it's the first time or if requested
    if not os.path.exists('output/duplicates_to_review.csv'):
        await export_duplicates_for_review(df_to_process)

    # Check if there's actually something to do
    if df_to_process.empty:
        print("Everything is already validated. Process finished.")
        return

    # 3. Execution (Process only the pending/retry targets)
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    async with httpx.AsyncClient(verify=False, limits=httpx.Limits(max_keepalive_connections=10)) as client:
        # Note: We pass the row and the shared client
        tasks = [check_url(client, semaphore, row, timeout=TIMEOUT) for row in df_to_process.itertuples(index=True)]
        results = await tqdm.gather(*tasks, desc="Validating URLs") 
    
    # 4. Merge & Save (The "Patching" logic)
    df_new_results = pd.DataFrame(results)
    
    # We combine the ones we didn't touch (already_ok) with the new attempts (new_results)
    # This keeps the full 17k records intact
    df_final = pd.concat([df_already_ok, df_new_results], ignore_index=True)
    
    # Optional: ensure no duplicates by firebase_id just in case
    df_final = df_final.drop_duplicates(subset=['firebase_id'], keep='last')

    # Save the updated database
    df_final.to_json(OUTPUT_JSON, orient='records', indent=4)
    print(f"Data successfully patched and saved to {OUTPUT_JSON}")

    # 5. Final Audit & Reports
    await eda_df_final(df_final, stage="Final")
    
    # Save the full updated JSON
    df_final.to_json(OUTPUT_JSON, orient='records', indent=4)
    
    # 6. Generate the "Non-200" CSV Report for Michael
    print("Generating reports...")
    errors_df = df_final[df_final['website_status'] != '200']
    
    # Define which columns we want in the error report
    potential_cols = ['firebase_id','name', 'website', 'url', 'website_status']
    available_cols = [c for c in potential_cols if c in errors_df.columns]
    
    errors_df[available_cols].to_csv(OUTPUT_CSV_ERRORS, index=False)
    
    # 7. Executive Summary
    total = len(df_final)
    valid = len(df_final[df_final['website_status'] == '200'])
    
    print(f"\n" + "="*40)
    print(f"CLEANUP TASK #1 SUMMARY")
    print(f"="*40)
    print(f"Total processed: {total}")
    print(f"Live (200 OK):   {valid}")
    print(f"Dead/Broken:     {total - valid}")
    print(f"Full data:       {OUTPUT_JSON}")
    print(f"Error report:    {OUTPUT_CSV_ERRORS}")
    print(f"="*40)

################################################################################
# MAIN ASYNC FUNCTION
################################################################################

async def main():
    if RUN_MODE == 'VALIDATE':
        await run_validation_workflow()
        
    elif RUN_MODE == 'MERGE':
        await run_deduplication_workflow()

if __name__ == "__main__":
    print("Starting URL validation process...")
    asyncio.run(main())
    

