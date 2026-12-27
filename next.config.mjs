export default {
  devIndicators:false,
  async rewrites(){return [{source:'/api/:op',destination:'http://127.0.0.1:8000/api/:op'}]}
}
