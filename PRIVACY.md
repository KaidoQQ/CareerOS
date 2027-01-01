# CareerOS privacy notice

This notice covers the local Windows application, the self-hosted workspace and the download site. If someone else runs your workspace, ask that operator who can access the host, logs and backups.

## What stays on your device

CareerOS saves profile details, job listings, drafts, cached AI results, contact history, application evidence and settings in the workspace. A CV may be referenced by path. Attachments, browser sessions and backups can contain additional copies of personal data. Profiles share some records, including the company directory. Use separate workspaces for independent users.

## Search and applications

Job boards and employer sites receive network requests and any search terms you submit. Scheduled searches can run while the service is active. Company discovery can send a company name and search keywords to Bing or Brave. Application forms can transmit contact details, answers and files as you fill them in. Check the destination before starting automation.

## AI and connected assistants

Drafting, question answering and CV tailoring can send job descriptions, questions, profile facts and CV text to the configured provider, such as Gemini or Infercom. Use manual editing to avoid these requests. A connected MCP client can receive records returned by its tools and pass them to its own model. Remove the server from the client to stop that connection.

## Gmail permissions and background checks

Google sign-in identifies the connected account. Gmail send access lets CareerOS send approved messages and attachments. Optional gmail.metadata access covers the entire mailbox. Reply checks read headers and message identifiers. Searching for replies outside a conversation can inspect unrelated messages. These checks do not download message bodies or attachments.

With sent-mail import enabled, CareerOS checks new sent headers, including mail unrelated to applications. It saves matching recipients, subjects, timestamps, message and thread IDs, application records and sync progress. Classification can be wrong. Check uncertain results in Gmail before taking action.

## Calendar

Separate Google permissions allow availability checks and management of calendars created by the app. CareerOS checks busy times on your primary calendar without reading event titles. Confirmed bookings create private reminders on a dedicated calendar. Local event references help reconcile changes.

## How to stop sharing

In Outreach, select manual Gmail checks to stop background polling and sent-mail import. Disconnect Gmail and Calendar separately to remove their local credentials. To withdraw Google access, review third-party connections in your Google Account. Revocation can affect both integrations using the same Google project.

Disable scheduled tasks and remove unused provider keys. External services and employers control the copies they receive under their own policies. Disconnecting does not recall mail, remove calendar events or erase previous applications.

## Retention and deletion

Local records can remain until you remove them. Uninstalling normally preserves the workspace. To erase it, first disconnect accounts, close the app and any local server, then remove the intended workspace and its separate backups, exports and browser data. Verify the workspace path before deletion. Removing a shared workspace affects all its users. Original files outside it remain.

## Download site and support

The demo uses fictional records and sends no analytics. The hosted home and beta pages count loads and clicks to open the demo. When a new beta request is accepted, a separate counter can record that event. Counts are grouped by UTC day and a predefined source such as LinkedIn. The counters contain no visitor IDs, URLs, IP addresses, contact details or form contents. We use no tracking cookies. Counts are cleared after 90 days on the next scheduled cleanup. Cloudflare processes network details for delivery and rate limiting. To skip counting, enable Global Privacy Control or Do Not Track, or open the page with ?metrics=off. Hosting providers receive ordinary request data such as IP addresses and browser details. Release and update requests can contact GitHub. The local demo does not submit applications.

For general questions, open an issue in the KaidoQQ/CareerOS GitHub repository. Issues are public. Keep personal information, credentials, CVs and mailbox contents out of issues. For private data held by a workspace operator or external service, contact that operator or service directly.

## Closed beta requests

If you apply on the website, CareerOS sends your name, email, optional GitHub username and short introduction to a Cloudflare Worker. The project maintainer uses this information to review requests and contact selected testers. Cloudflare processes your IP address for rate limiting. The application table in Cloudflare D1 stores the form fields and consent time for 30 days, then removes expired entries on the next hourly cleanup. Requests do not create an account or grant access. Do not include a CV, passwords or sensitive details.
