# CareerOS Windows beta

Use Windows 10 or 11 x64 with WebView2 and Microsoft Visual C++ v14 x64.
Keep Windows security features enabled. A beta can show an unknown publisher.

## Get the installer

1. Visit [the official beta page](https://kaidoqq.github.io/CareerOS/beta.html).
   If it says “Coming soon”, the installer is not available yet.
2. Open the private download and sign in to Drive with the invited account.
   If access is denied, check the selected account and contact the organizer.
   Do not forward the files or request public sharing.
3. Download the installer named on the page. In PowerShell, run
   `Get-FileHash -Algorithm SHA256 -LiteralPath 'C:\path\to\installer.exe'`
   using the actual path. Compare all 64 characters with the page.
   Stop if the hash differs or Windows blocks the installer.
4. Save your work, close CareerOS completely and disconnect its MCP clients.
   Run the verified installer. Reopen CareerOS and check the version in About.

## Try one real job in about ten minutes

- Use your own public vacancy link in Parse Plus. Compare the company,
  title, location, work model and salary with the listing.
- Write a short draft, save it and find it on the board. Restart the app
  and check that the vacancy and draft are still there.
- Switch between English and Russian. Try the guided tour from Overview.
- Check Updates in About. Background checks are optional.
  For an offered beta, download through the invited account, select the file
  in CareerOS and confirm installation on exit. Check the version and draft again.

No application, email, AI account or Gmail connection is required. Avoid
sending anything just to test. If a submission has an uncertain result,
check it with the employer before retrying.

## Report privately

In Settings, open Feedback and bug reports. Review the preview before sharing
with the organizer. Include the app version, Windows version, steps, expected
result and actual result. Leave out personal documents, links with tokens,
contact details, screenshots and unredacted logs.
