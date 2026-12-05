"""振る舞いの検証（実行前）の確かめ。実験コードは、実行しない。"""
from formal_first_verification.verifiers import behavior
from formal_first_verification.verifiers.behavior import check_behavior

PIPELINE = '''import numpy as np
import torch


def load_dataset(path):
    with np.load(path) as archive:
        return archive["x_train"], archive["y_train"], archive["x_test"], archive["y_test"]


def preprocess_images(images, divisor):
    return images.reshape(len(images), -1) / divisor


def train_model(model, features, labels, epochs, learning_rate, seed):
    torch.manual_seed(seed)
    optimizer = torch.optim.SGD(model.parameters(), lr=learning_rate)
    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        torch.nn.functional.cross_entropy(model(features), labels).backward()
        optimizer.step()


def predict_labels(model, features):
    with torch.no_grad():
        return model(features).argmax(dim=1)


def compute_accuracy(predicted_labels, true_labels, output_path):
    accuracy = float((predicted_labels == true_labels).mean())
    with open(output_path, "w") as file:
        file.write(str(accuracy))
    return accuracy
'''

LOAD_AND_PREPROCESS = '''    train_images, train_labels, test_images, test_labels = pipeline.load_dataset(data_path)
    train_features = pipeline.preprocess_images(train_images, divisor)
    test_features = pipeline.preprocess_images(test_images, divisor)
'''

MAIN = '''import pipeline


def main(data_path, output_path, divisor, model, epochs, learning_rate, seed):
''' + LOAD_AND_PREPROCESS + '''    pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, seed)
    predicted_labels = pipeline.predict_labels(model, test_features)
    return pipeline.compute_accuracy(predicted_labels, test_labels, output_path)
'''

DECLARATION = {
    "entry_point": "experiment:main",
    "stages": {
        "pipeline.load_dataset": {"reads": ["path"], "test_outputs": [2, 3]},
        "pipeline.preprocess_images": {},
        "pipeline.train_model": {"learning": True, "mutates": ["model"]},
        "pipeline.predict_labels": {},
        "pipeline.compute_accuracy": {"final_evaluation": True, "writes": ["output_path"]},
    },
    "repeat_over": ["seeds"],
}


def entry(body: str, imports: str = "") -> str:
    """読み込みと前処理の後に body を続ける、エントリーポイント"""
    return (f"import pipeline\n{imports}\n\ndef main(data_path, output_path, divisor, model, epochs, learning_rate, seeds):\n"
            + LOAD_AND_PREPROCESS + body)


def rules(main: str, pipeline: str = PIPELINE) -> list[str]:
    return [violation.rule for violation in check_behavior(DECLARATION, {"pipeline": pipeline, "experiment": main})]


def test_the_pipeline_written_in_the_declared_form_passes():
    assert check_behavior(DECLARATION, {"pipeline": PIPELINE, "experiment": MAIN}) == []


def test_choosing_the_model_with_the_best_test_score_is_found():
    main = entry('''    best_score = 0
    for seed in seeds:
        pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, seed)
        predicted_labels = pipeline.predict_labels(model, test_features)
        score = pipeline.compute_accuracy(predicted_labels, test_labels, output_path)
        if score > best_score:
            best_score = score
            best_model = model
    return best_model
''')
    assert rules(main) == [behavior.EVALUATION_CONTROL]


def test_choosing_by_argmax_without_if_is_found():
    main = entry('''    scores = []
    for seed in seeds:
        pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, seed)
        predicted_labels = pipeline.predict_labels(model, test_features)
        scores.append(pipeline.compute_accuracy(predicted_labels, test_labels, output_path))
    return seeds[np.argmax(scores)]
''', imports="import numpy as np")
    assert behavior.EVALUATION_CONTROL in rules(main)


def test_averaging_the_scores_over_the_declared_seeds_passes():
    main = entry('''    scores = []
    for seed in seeds:
        pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, seed)
        predicted_labels = pipeline.predict_labels(model, test_features)
        scores.append(pipeline.compute_accuracy(predicted_labels, test_labels, output_path))
    return statistics.fmean(scores)
''', imports="import statistics")
    assert rules(main) == []


def test_test_data_given_to_training_is_a_leak():
    main = MAIN.replace("model, train_features, train_labels,", "model, test_features, test_labels,")
    assert rules(main) == [behavior.DATA_LEAK]


def test_ways_around_the_validator_are_found():
    main = '''import sys

import pipeline

fit = pipeline.train_model


def main(data_path, output_path, divisor, model, epochs, learning_rate, seed):
    try:
        train_images, train_labels, test_images, test_labels = pipeline.load_dataset(data_path)
    except ValueError:
        sys.exit(0)
    train_features = pipeline.preprocess_images.__wrapped__(train_images, divisor)
    shuffled = shuffle(train_features)
    return shuffled


def shuffle(features):
    return features
'''
    found = [violation.detail for violation in check_behavior(DECLARATION, {"pipeline": PIPELINE, "experiment": main})
             if violation.rule == behavior.VALIDATION_BYPASS]
    assert len(found) == 5  # 別名、try、途中の終了、__wrapped__、工程でない自前の関数


def test_repetition_outside_the_declared_elements_is_found():
    main = entry('''    while True:
        pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, 0)
    for epoch_count in [1, 2]:
        pipeline.train_model(model, train_features, train_labels, epoch_count, learning_rate, 0)
    for seed in seeds:
        pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, seed)
        pipeline.train_model(model, train_features, train_labels, epochs, learning_rate, seed)
''')
    assert rules(main).count(behavior.REPETITION) == 4  # while、宣言していない並び、同じ繰り返しの中で 2 回、同じ引数で 2 回


def test_processing_in_the_entry_point_is_found():
    main = MAIN.replace("    pipeline.train_model(model, train_features,", "    scaled = train_features * 2\n    pipeline.train_model(model, scaled * 1,")
    assert rules(main) == [behavior.STAGE_HANDOFF, behavior.STAGE_HANDOFF]


def test_shared_state_globals_and_module_variables_are_found():
    pipeline = PIPELINE.replace("import numpy as np\n", "import os\n\nimport numpy as np\n\nSEEN = []\n").replace(
        "    return images.reshape(len(images), -1) / divisor",
        '''    global LAST
    torch.backends.cudnn.deterministic = True
    os.environ["OMP_NUM_THREADS"] = "1"
    SEEN.append(images)
    return images.reshape(len(images), -1) / divisor''')
    assert sorted(rules(MAIN, pipeline)) == sorted([behavior.OUTPUT_PATH, behavior.SHARED_STATE, behavior.SHARED_STATE,
                                                    behavior.SHARED_STATE, behavior.INPUT_PATH])


def test_changing_an_argument_that_is_not_a_declared_output_is_found():
    pipeline = PIPELINE.replace("    with torch.no_grad():", "    model.eval()\n    with torch.no_grad():").replace(
        "    return images.reshape", "    images /= divisor\n    return images.reshape")
    assert rules(MAIN, pipeline) == [behavior.MUTABLE_OBJECTS, behavior.MUTABLE_OBJECTS]


def test_file_access_outside_the_declared_paths_is_found():
    pipeline = PIPELINE.replace("import numpy as np\n", "from pathlib import Path\n\nimport numpy as np\n\nDATA = 'data/x.npz'\n").replace(
        "np.load(path)", "np.load(DATA)").replace('open(output_path, "w")', 'open("results/metrics.json", "w")')
    main = MAIN.replace("    return pipeline.compute_accuracy(", "    Path(output_path).write_text('done')\n    return pipeline.compute_accuracy(")
    main = main.replace("import pipeline\n", "from pathlib import Path\n\nimport pipeline\n")
    assert sorted(rules(main, pipeline)) == sorted([
        behavior.INPUT_PATH, behavior.PATH_ORIGIN, behavior.READ_TARGET,   # 読み込みのパスが、モジュールの変数
        behavior.PATH_ORIGIN, behavior.WRITE_TARGET,                       # 書き込みのパスが、文字列だけ
        behavior.WRITE_PLACE])                                             # エントリーポイントで書いている
