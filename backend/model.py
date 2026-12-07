import base64
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from inference_sdk import InferenceConfiguration, InferenceHTTPClient


load_dotenv(Path(__file__).resolve().parent / ".env")


class ModelConfigurationError(RuntimeError):
    pass


class ModelResponseError(RuntimeError):
    pass


def normalize_label(label):
    label = re.sub(r"[^a-z0-9]+", "_", str(label).strip().lower())
    return label.strip("_")


def extract_predictions(result):
    candidates = []

    def visit(value):
        if isinstance(value, dict):
            predictions = value.get("predictions")
            if isinstance(predictions, list):
                candidates.extend(predictions)
            for nested in value.values():
                if isinstance(nested, (dict, list)):
                    visit(nested)
        elif isinstance(value, list):
            for nested in value:
                visit(nested)

    visit(result)

    predictions = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        label = item.get("class") or item.get("label") or item.get("class_name")
        confidence = item.get("confidence")
        if label is not None and confidence is not None:
            predictions.append(
                {"label": normalize_label(label), "score": float(confidence)}
            )

    unique = {}
    for prediction in predictions:
        unique[prediction["label"]] = max(
            prediction["score"], unique.get(prediction["label"], 0.0)
        )

    top_predictions = [
        {"label": label, "score": score}
        for label, score in sorted(unique.items(), key=lambda item: item[1], reverse=True)
    ]
    if not top_predictions:
        raise ModelResponseError("The classification workflow returned no predictions.")
    return top_predictions


def classify_image(image_bytes, content_type="image/jpeg"):
    api_key = os.getenv("ROBOFLOW_API_KEY")
    workspace_name = os.getenv("ROBOFLOW_WORKSPACE")
    workflow_id = os.getenv("ROBOFLOW_WORKFLOW_ID")
    if not api_key or not workspace_name or not workflow_id:
        raise ModelConfigurationError("The classification model is not configured.")

    client = InferenceHTTPClient(
        api_url=os.getenv("ROBOFLOW_API_URL", "https://serverless.roboflow.com"),
        api_key=api_key,
    ).configure(InferenceConfiguration(api_key_transport="header"))

    encoded_image = base64.b64encode(image_bytes).decode("ascii")
    result = client.run_workflow(
        workspace_name=workspace_name,
        workflow_id=workflow_id,
        images={"image": f"data:{content_type};base64,{encoded_image}"},
        use_cache=True,
    )
    return extract_predictions(result)
