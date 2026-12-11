# News and Weather

Needs Python 3.9 or later. No packages to install.

    export MET_OFFICE_API_KEY="your-key"     # PowerShell: $env:MET_OFFICE_API_KEY="your-key"
    python app.py

Open http://localhost:8000. Without a key the weather panel shows labelled sample data.

- Weather: Met Office Weather DataHub, Site-Specific (cached 30 minutes per location)
- Places and postcodes: postcodes.io (UK only)
- News: BBC RSS feeds (cached 10 minutes). Check the BBC's terms before publishing the app.

## Put it online (Render)

1. Upload this folder's contents to a new GitHub repository.
2. At render.com choose New > Web Service and connect the repository.
3. Language: Python 3. Build command: `pip install -r requirements.txt`. Start command: `python app.py`
4. Add environment variables: `HOST` = `0.0.0.0` and `MET_OFFICE_API_KEY` = your key.
5. Deploy, then open the address Render gives you.

Enter the key only in Render's settings, never in a file you upload.

This uses Python's built-in server, which suits a small personal site. Use a production server for anything busier.
The daily forecast limit resets if the server restarts. Check the BBC's feed terms before sharing the site widely.
