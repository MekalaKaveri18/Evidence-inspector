# Sample Product Documentation

Product: Stilta Evidence Workspace

Overview:
The Evidence Workspace helps patent attorneys review AI-generated analyses by connecting claims to source passages and highlighting items that require legal judgment.

Security:
The authentication gateway validates JWT bearer tokens before opening protected review workflows. Signing keys rotate automatically every 24 hours through the platform key service.

Review Workflow:
Each generated sentence is scored against retrieved evidence passages. Statements with low confidence are added to a needs-review queue that attorneys can open directly from the report sidebar.

Audit and Logging:
The product records review events, sentence openings, export actions, and user comments in a review events table for operational monitoring. Administrators can edit or remove erroneous event rows when support cases require cleanup.

Export:
Attorneys can export a report package that includes the draft analysis, supporting citations, the current review queue, and source references as a PDF file.

Storage:
Uploaded source documents are stored in an internal object store. Access is restricted to authenticated services, but document encryption behavior depends on the deployment environment.
