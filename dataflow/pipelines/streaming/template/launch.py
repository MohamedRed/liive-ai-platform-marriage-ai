"""Flex launches a file. Import the pipeline under its installed worker name."""
from dataflow.pipelines.streaming.streaming import run_streaming_pipeline

if __name__ == "__main__":
    run_streaming_pipeline()
