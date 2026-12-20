# Neural Network Projects (TensorFlow)

Hands-on neural network experiments built with **TensorFlow / Keras**. The first project trains an MLP (multilayer perceptron) with dropout on the **Fashion-MNIST** dataset for image classification.

## Model

```
Input (28×28) → Flatten → Dense(128, ReLU) → Dropout(0.2) → Dense(10, Softmax)
```

- Normalized pixel values (0–1) before training
- Trained for 100 epochs with Adam + sparse categorical cross-entropy
- Predicts all 10 fashion classes (T-shirt, Trouser, Dress, Sneaker, …) and visualizes predictions for sample images

## Run

Open `Image_Classification via TensorFlow` (a Python script) and execute top-to-bottom:

```bash
pip install tensorflow numpy matplotlib
python "Image_Classification via TensorFlow"
```

## License

No license specified — for learning/reference use.