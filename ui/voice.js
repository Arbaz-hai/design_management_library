import { pipeline, env } from './runtime/transformers.min.js'
env.allowLocalModels = false
env.backends.onnx.wasm.numThreads = 1
env.backends.onnx.wasm.wasmPaths = new URL('./runtime/', self.location.href).href
let whisper
async function transcribe(samples) {
  whisper ??= await pipeline('automatic-speech-recognition','Xenova/whisper-tiny.en',
    {dtype:'q8',revision:'79fb389fc764e7c395bd330e9531d9d32ada7049'})
  return (await whisper(samples)).text.trim()
}
self.onmessage = async ({data}) => {
  try {
    const result = await transcribe(data.samples)
    self.postMessage({id:data.id,result})
  } catch (error) {
    self.postMessage({id:data.id,error:String(error.message).slice(0,160)})
  }
}
