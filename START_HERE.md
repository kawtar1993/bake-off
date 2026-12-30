# Starter kit: Model bake-off

Read `subject.md` first: it says what to build, what is provided and how to submit.
You need [uv](https://docs.astral.sh/uv/).

`fake-llm/` is a small simulator of a model API, so you can work without any key or cost.
Do not include it in your submission.

## Start the simulator (PowerShell, in this folder)

    $env:FAKE_LLM_FIXTURES_DIR = "$PWD\fixtures"
    uv run --no-project --with ./fake-llm uvicorn fake_llm.app:app --port 8100

Its address is `http://127.0.0.1:8100/v1`; any text works as the API key. When the subject sets
`FAKE_LLM_FIXTURES_DIR`, set it the same way before the last command.
On macOS or Linux, write `export NAME=value` instead of `$env:NAME = "value"`.

## Submit

A `.zip` of your work (20 MB at most), or a public Git repository on GitHub with the full
40-character commit id.
