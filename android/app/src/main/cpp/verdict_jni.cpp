// Native classifier: one SMS in, one grammar-constrained JSON verdict out.
//
// Kept deliberately small. The Kotlin side owns everything else (input building,
// parsing, threading). One Engine per loaded model; calls on an Engine must be
// serialised by the caller (LlamaClassifier holds a mutex).

#include <jni.h>
#include <android/log.h>

#include <algorithm>
#include <string>
#include <vector>

#include "ggml-backend.h"
#include "llama.h"

#define TAG "ushaar-native"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, TAG, __VA_ARGS__)

namespace {

struct Engine {
    llama_model *model = nullptr;
    llama_context *ctx = nullptr;
    const llama_vocab *vocab = nullptr;
};

void log_to_android(ggml_log_level level, const char *text, void *) {
    if (level >= GGML_LOG_LEVEL_WARN) __android_log_print(ANDROID_LOG_WARN, TAG, "%s", text);
}

std::string to_std(JNIEnv *env, jstring s) {
    const char *chars = env->GetStringUTFChars(s, nullptr);
    std::string out(chars ? chars : "");
    if (chars) env->ReleaseStringUTFChars(s, chars);
    return out;
}

// The model's output is ASCII JSON (grammar-enforced), so NewStringUTF is safe.
jstring to_java(JNIEnv *env, const std::string &s) { return env->NewStringUTF(s.c_str()); }

bool decode_tokens(llama_context *ctx, std::vector<llama_token> &tokens, int n_batch) {
    for (size_t i = 0; i < tokens.size(); i += n_batch) {
        int n = std::min<int>(n_batch, static_cast<int>(tokens.size() - i));
        if (llama_decode(ctx, llama_batch_get_one(tokens.data() + i, n)) != 0) return false;
    }
    return true;
}

}  // namespace

extern "C" JNIEXPORT void JNICALL
Java_app_ushaar_inference_NativeBridge_init(JNIEnv *env, jobject, jstring native_lib_dir) {
    llama_log_set(log_to_android, nullptr);
    ggml_backend_load_all_from_path(to_std(env, native_lib_dir).c_str());
    llama_backend_init();
}

extern "C" JNIEXPORT jlong JNICALL
Java_app_ushaar_inference_NativeBridge_load(JNIEnv *env, jobject, jstring model_path,
                                              jint n_threads, jint n_ctx) {
    auto mparams = llama_model_default_params();
    mparams.load_mode = LLAMA_LOAD_MODE_MMAP;  // the 1.3 GB file is paged in, not copied
    llama_model *model = llama_model_load_from_file(to_std(env, model_path).c_str(), mparams);
    if (!model) {
        LOGE("model load failed");
        return 0;
    }
    auto cparams = llama_context_default_params();
    cparams.n_ctx = static_cast<uint32_t>(n_ctx);
    cparams.n_batch = static_cast<uint32_t>(n_ctx);
    cparams.n_threads = n_threads;
    cparams.n_threads_batch = n_threads;
    llama_context *ctx = llama_init_from_model(model, cparams);
    if (!ctx) {
        LOGE("context init failed");
        llama_model_free(model);
        return 0;
    }
    auto *engine = new Engine{model, ctx, llama_model_get_vocab(model)};
    LOGI("model loaded, n_ctx=%d threads=%d", n_ctx, n_threads);
    return reinterpret_cast<jlong>(engine);
}

extern "C" JNIEXPORT jstring JNICALL
Java_app_ushaar_inference_NativeBridge_classify(JNIEnv *env, jobject, jlong handle,
                                                  jstring prompt_j, jstring grammar_j,
                                                  jint max_tokens) {
    auto *engine = reinterpret_cast<Engine *>(handle);
    if (!engine) return to_java(env, "");
    const std::string prompt = to_std(env, prompt_j);
    const std::string grammar = to_std(env, grammar_j);

    // Fresh state per message: no message can influence the verdict on another.
    llama_memory_clear(llama_get_memory(engine->ctx), true);

    // The prompt already contains the chat-template special tokens, so parse them.
    int n = -llama_tokenize(engine->vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()),
                            nullptr, 0, false, true);
    std::vector<llama_token> tokens(n);
    if (llama_tokenize(engine->vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()),
                       tokens.data(), n, false, true) < 0) {
        LOGE("tokenize failed");
        return to_java(env, "");
    }
    const int n_ctx = static_cast<int>(llama_n_ctx(engine->ctx));
    if (static_cast<int>(tokens.size()) + max_tokens > n_ctx) {
        LOGE("prompt too long: %zu tokens", tokens.size());
        return to_java(env, "");
    }
    if (!decode_tokens(engine->ctx, tokens, n_ctx)) {
        LOGE("prompt decode failed");
        return to_java(env, "");
    }

    auto sparams = llama_sampler_chain_default_params();
    llama_sampler *chain = llama_sampler_chain_init(sparams);
    llama_sampler *gram = llama_sampler_init_grammar(engine->vocab, grammar.c_str(), "root");
    if (!gram) {
        LOGE("grammar parse failed");
        llama_sampler_free(chain);
        return to_java(env, "");
    }
    llama_sampler_chain_add(chain, gram);
    llama_sampler_chain_add(chain, llama_sampler_init_greedy());

    std::string out;
    char piece[256];
    for (int i = 0; i < max_tokens; ++i) {
        llama_token tok = llama_sampler_sample(chain, engine->ctx, -1);
        if (llama_vocab_is_eog(engine->vocab, tok)) break;
        int len = llama_token_to_piece(engine->vocab, tok, piece, sizeof(piece), 0, false);
        if (len > 0) out.append(piece, len);
        if (!out.empty() && out.back() == '}') break;  // the grammar ends at the closing brace
        std::vector<llama_token> next{tok};
        if (!decode_tokens(engine->ctx, next, 1)) {
            LOGE("token decode failed");
            break;
        }
    }
    llama_sampler_free(chain);
    return to_java(env, out);
}

extern "C" JNIEXPORT void JNICALL
Java_app_ushaar_inference_NativeBridge_free(JNIEnv *, jobject, jlong handle) {
    auto *engine = reinterpret_cast<Engine *>(handle);
    if (!engine) return;
    llama_free(engine->ctx);
    llama_model_free(engine->model);
    delete engine;
}
