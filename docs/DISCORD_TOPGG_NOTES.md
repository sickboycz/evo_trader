# Discord Integration Notes (Top.gg guide synthesis)

This project will use a **self-hosted CouncilBot** for sensitive operations.  
If you add third-party bots from Top.gg, follow these principles:

## Evaluate bots before adding
- Prefer verified / widely used bots with high uptime, strong reviews, and recent updates.
- Avoid bots with poor uptime, sparse documentation, or excessive permissions.

## Permissions: least privilege
Grant only what is needed:
- Send Messages
- Read Message History
- Embed Links
- Use Slash Commands  
Avoid admin/manage-guild unless absolutely required.

## Operational best practices
- Test bots in a private test channel first.
- Use separate channels for different bot categories (e.g., #market-news vs #council) to avoid spam.
- Review privacy policies and data handling.
- Consider self-hosting open-source bots for full control.

These points are derived from the attached Top.gg guide PDF.
