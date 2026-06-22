try:
    from inference.model_manager import ModelManager, model_manager
    from inference.training import fine_tune_model, train_model
except ModuleNotFoundError:
    from model_manager import ModelManager, model_manager
    from training import fine_tune_model, train_model

__all__ = [
    "fine_tune_model",
    "ModelManager",
    "model_manager",
    "train_model",
]
