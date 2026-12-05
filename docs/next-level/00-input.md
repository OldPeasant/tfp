# Original input (verbatim, 2026-12-03)

```text
I would like to transform TFP into something new, better, bigger.

Up to now it was focused on getting a piece of software written in a short time. The basis was the initial brief/spec, and then maybe some adjustments.

Where I want to go now is this:
I want things setup for continuous development of a project. Throughout the lifetime of the project, many things might be added, changed or removed again.
And the biggest change: It should not only be about developing the software, but it should also include operations.
So it would include the whole DevOps part of a software projects:
- Deploying it to different environments
- Having guards that e.g. a version can only be deployed to a PROD environment if we have some evidence of it working on a DEV or QA environment.
  This might include smoke tests and integration tests.
- And we need to read metrics, telemetry etc.
- Based on the results of metrics etc the agents should identify weaknesses and potential improvements. Not ony about the code in the software itself but also changes in the environments the software runs in and also architectural changes.

I imagine we'd have to add new layers like MCP actions to have strict control on what happens outside pure development of the code.
E.g. we might not give the agents access to any secrets or production data. But we might allow agents to get actual data from a DEV environment, maybe even write access, but never allow them to access any production data.

These are just some rough ideas. Let us discuss these and have all results of the discussions written to .md files. There's quite some work to be done before we start writing actual changes in the code.
```
